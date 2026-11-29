"""Version-one persistent contracts. Monetary values cross boundaries as strings."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, is_dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from zoneinfo import ZoneInfo

D = Decimal
CENT = D("0.01")
ZERO = D(0)
CALENDAR = "XNYS-fixture-v1"
FIRST, LAST = date(2024, 11, 18), date(2024, 12, 13)
NY = ZoneInfo("America/New_York")
STRATEGIES = ("buy_hold", "moving_average", "mean_reversion")


class ExperimentError(ValueError):
    """Invalid input, incomplete engine output or inconsistent run archive."""


def encode(value):
    def convert(item):
        if is_dataclass(item):
            return asdict(item)
        if isinstance(item, D):
            return format(item, "f")
        if isinstance(item, date):
            return item.isoformat()
        raise TypeError(type(item).__name__)

    return (
        json.dumps(value, default=convert, sort_keys=True, indent=2, allow_nan=False)
        + "\n"
    ).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def load_json(path: Path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ExperimentError(f"duplicate field: {key}")
            result[key] = value
        return result

    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def fields(obj, required, optional=()):
    if (
        not isinstance(obj, dict)
        or set(obj) - set(required) - set(optional)
        or set(required) - set(obj)
    ):
        raise ExperimentError(
            f"expected fields {sorted(required)}, optional {sorted(optional)}"
        )


def version(obj):
    if type(obj.get("schema_version")) is not int or obj["schema_version"] != 1:
        raise ExperimentError("unsupported schema_version; expected 1")


def integer(value, name, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ExperimentError(f"{name} must be an integer from {low} to {high}")
    return value


def money(value, name, low=ZERO):
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9]{1,12}(\.[0-9]{1,2})?", value
    ):
        raise ExperimentError(
            f"{name} must be USD text with at most two decimal places"
        )
    try:
        result = D(value)
    except InvalidOperation as exc:
        raise ExperimentError(f"invalid {name}") from exc
    if result < low:
        raise ExperimentError(f"{name} must be at least {low}")
    return result


def day(value):
    if not isinstance(value, str):
        raise ExperimentError("expected ISO session date")
    result = date.fromisoformat(value)
    if result.isoformat() != value or not FIRST <= result <= LAST:
        raise ExperimentError(f"date outside fixture calendar: {value}")
    return result


def is_session(d):
    return d.weekday() < 5 and d != date(2024, 11, 28)


def stamp(d, close):
    hour, minute = ((13 if d == date(2024, 11, 29) else 16), 0) if close else (9, 31)
    return datetime.combine(d, time(hour, minute), NY).astimezone(timezone.utc)


@dataclass(frozen=True)
class StrategyConfig:
    schema_version: int
    strategy: str
    lookback: int
    entry_discount_bps: int
    initial_cash_usd: D
    fee_usd: D
    slippage_bps: int
    fill_model: str
    calendar: str
    start: date
    end: date
    seed: int

    @classmethod
    def parse(cls, obj):
        fields(obj, cls.__annotations__)
        version(obj)
        if (
            obj["strategy"] not in STRATEGIES
            or obj["calendar"] != CALENDAR
            or obj["fill_model"] != "next_session_open_minute"
        ):
            raise ExperimentError("unsupported strategy, calendar or fill model")
        start, end = day(obj["start"]), day(obj["end"])
        if end < start or not all(map(is_session, (start, end))):
            raise ExperimentError("expected ordered trading session boundaries")
        return cls(
            **{
                **obj,
                "start": start,
                "end": end,
                "lookback": integer(obj["lookback"], "lookback", 2, 252),
                "entry_discount_bps": integer(
                    obj["entry_discount_bps"], "entry_discount_bps", 0, 9999
                ),
                "seed": integer(obj["seed"], "seed", 0, 2**32 - 1),
                "slippage_bps": integer(obj["slippage_bps"], "slippage_bps", 0, 9999),
                "initial_cash_usd": money(
                    obj["initial_cash_usd"], "initial cash", CENT
                ),
                "fee_usd": money(obj["fee_usd"], "fee"),
            }
        )


@dataclass(frozen=True)
class Session:
    date: date
    open: D
    close: D
    split: int = 1
    dividend: D = ZERO
    delist_cash: D | None = None


@dataclass(frozen=True)
class DatasetManifest:
    schema_version: int
    dataset_id: str
    symbol: str
    source: str
    entitlement: str
    currency: str
    timezone: str
    calendar: str
    sessions: tuple[Session, ...]

    @classmethod
    def parse(cls, obj):
        fields(obj, cls.__annotations__)
        version(obj)
        if (obj["currency"], obj["timezone"], obj["calendar"]) != (
            "USD",
            "America/New_York",
            CALENDAR,
        ):
            raise ExperimentError("unsupported currency, timezone or calendar")
        for key in ("dataset_id", "source", "entitlement"):
            if not isinstance(obj[key], str) or not obj[key].strip():
                raise ExperimentError(f"missing {key}")
        if not isinstance(obj["symbol"], str) or not re.fullmatch(
            r"[A-Z]{1,8}", obj["symbol"]
        ):
            raise ExperimentError("invalid symbol")
        if not isinstance(obj["sessions"], list) or not obj["sessions"]:
            raise ExperimentError("empty or invalid sessions")
        bars = []
        for row in obj["sessions"]:
            fields(row, ("date", "open", "close"), ("split", "dividend", "delist_cash"))
            d = day(row["date"])
            if not is_session(d):
                raise ExperimentError(f"exchange closed on {d}")
            if bars:
                prev = bars[-1]
                expected = prev.date + timedelta(days=1)
                while not is_session(expected):
                    expected += timedelta(days=1)
                if d != expected or prev.delist_cash is not None:
                    raise ExperimentError(
                        f"missing, unordered or post-delisting session: {d}"
                    )
            bars.append(
                Session(
                    d,
                    money(row["open"], "open", CENT),
                    money(row["close"], "close", CENT),
                    integer(row.get("split", 1), "split", 1, 100),
                    money(row.get("dividend", "0"), "dividend"),
                    money(row["delist_cash"], "delist cash")
                    if "delist_cash" in row
                    else None,
                )
            )
        return cls(**{**obj, "sessions": tuple(bars)})


@dataclass(frozen=True)
class Trade:
    signal_utc: datetime
    fill_utc: datetime
    quantity: int
    price_usd: D
    fee_usd: D
    reason: str


@dataclass(frozen=True)
class EquityPoint:
    timestamp_utc: datetime
    cash_usd: D
    quantity: int
    equity_usd: D


@dataclass(frozen=True)
class EvaluationMetrics:
    net_return: D
    max_drawdown: D
    sharpe: D | None
    turnover: D
    fees_usd: D
    benchmark_return: D
    excess_return: D


@dataclass(frozen=True)
class RunSpec:
    schema_version: int
    engine_version: str
    engine_sha256: str
    strategy_sha256: str
    config_sha256: str
    dataset_sha256: str
    seed: int
