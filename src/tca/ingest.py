import json
import re
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, fields
from datetime import timedelta
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

import polars as pl

from . import SCHEMA_VERSION
from .domain import ChildFill, DataError, ParentOrder, Quote, Side, Trade, amount, timestamp


@dataclass(frozen=True)
class Settings:
    max_quote_age_seconds: int
    markout_seconds: int


@dataclass
class Replay:
    orders: list[ParentOrder]
    fills: list[ChildFill]
    quotes: list[Quote]
    trades: list[Trade]
    settings: Settings
    manifest: dict
    hashes: dict[str, str]


def metadata(raw: bytes, name: str) -> dict:
    try:
        value = json.loads(raw)
    except (ValueError, UnicodeDecodeError) as exc:
        raise DataError(f"{name}: invalid JSON") from exc
    if (
        not isinstance(value, dict)
        or type(value.get("schema_version")) is not int
        or value["schema_version"] != SCHEMA_VERSION
    ):
        raise DataError(f"{name}: expected schema_version {SCHEMA_VERSION}")
    return value


def records[T](raw: bytes, name: str, model: type[T], converters: dict[str, Callable]) -> list[T]:
    try:
        frame = pl.read_csv(raw, infer_schema=False)
    except pl.exceptions.PolarsError as exc:
        raise DataError(f"{name}: malformed CSV: {exc}") from exc
    if set(frame.columns) != {field.name for field in fields(model)}:
        raise DataError(f"{name}: unexpected column names")
    result = []
    for number, row in enumerate(frame.iter_rows(named=True), 2):
        try:
            for key, value in row.items():
                if value is None:
                    raise DataError(f"missing {key}")
                if key in converters:
                    row[key] = converters[key](value)
                elif not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", value):
                    raise DataError(f"invalid {key}")
            result.append(model(**row))
        except (ValueError, OverflowError) as exc:
            raise DataError(f"{name} row {number}: {exc}") from exc
    return result


def unique(values, label: str):
    seen = set()
    for value in values:
        if value in seen:
            raise DataError(f"duplicate {label}: {value}")
        seen.add(value)


def load(directory: Path, config: Path) -> Replay:
    names = ("orders.csv", "fills.csv", "quotes.csv", "trades.csv", "manifest.json")
    files = {name: (directory / name).read_bytes() for name in names}
    files["config"] = config.read_bytes()
    manifest = metadata(files["manifest.json"], "manifest")
    for key in ("dataset", "source", "entitlements", "session"):
        if not isinstance(manifest.get(key), str) or not manifest[key].strip():
            raise DataError(f"manifest: missing {key}")
    if "seed" not in manifest:
        raise DataError("manifest: seed required (null for hand-authored data)")
    settings = metadata(files["config"], "config")
    for key in ("max_quote_age_seconds", "markout_seconds"):
        if type(settings.get(key)) is not int or not 1 <= settings[key] <= 86400:
            raise DataError(f"config: {key} must be 1..86400 seconds")
    config_values = Settings(settings["max_quote_age_seconds"], settings["markout_seconds"])
    orders = records(
        files["orders.csv"],
        "orders",
        ParentOrder,
        {"arrival": timestamp, "horizon": timestamp, "side": Side, "quantity": amount},
    )
    fills = records(
        files["fills.csv"],
        "fills",
        ChildFill,
        {
            "ts": timestamp,
            "price": amount,
            "quantity": amount,
            "fee": lambda v: amount(v, signed=True),
        },
    )
    quotes = records(
        files["quotes.csv"], "quotes", Quote, {"ts": timestamp, "bid": amount, "ask": amount}
    )
    trades = records(
        files["trades.csv"], "trades", Trade, {"ts": timestamp, "price": amount, "quantity": amount}
    )
    if not orders:
        raise DataError("orders: at least one parent required")
    unique((o.order_id for o in orders), "order_id")
    unique((f.fill_id for f in fills), "fill_id")
    unique(((q.symbol, q.ts) for q in quotes), "symbol/quote timestamp")
    by_id = {o.order_id: o for o in orders}
    for o in orders:
        if o.currency != "USD" or o.horizon < o.arrival:
            raise DataError(f"{o.order_id}: expected USD and horizon at or after arrival")
    totals = defaultdict(Decimal)
    for f in fills:
        order = by_id.get(f.order_id)
        if order is None or not order.arrival <= f.ts <= order.horizon:
            raise DataError(f"{f.fill_id}: unknown parent or fill outside order window")
        try:
            f.ts + timedelta(seconds=config_values.markout_seconds)
        except OverflowError as exc:
            raise DataError(f"{f.fill_id}: markout outside timestamp range") from exc
        totals[f.order_id] += f.quantity
        if totals[f.order_id] > order.quantity:
            raise DataError(f"{f.order_id}: filled quantity exceeds order")
    if any(q.ask < q.bid for q in quotes):
        raise DataError("quotes: crossed bid/ask")
    return Replay(
        sorted(orders, key=lambda o: o.order_id),
        sorted(fills, key=lambda f: (f.ts, f.fill_id)),
        quotes,
        trades,
        config_values,
        manifest,
        {name: sha256(raw).hexdigest() for name, raw in files.items()},
    )
