"""Version-one synthetic market data. All timestamps are UTC and quantities are shares."""

import json
import re
from bisect import bisect_right
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Optional

D = Decimal
ZERO = D(0)


class InputError(ValueError):
    """The input cannot support a trustworthy replay."""


def number(value, *, positive=False):
    if type(value) not in (int, str):
        raise InputError("expected a decimal string or integer")
    try:
        result = D(value)
    except InvalidOperation as exc:
        raise InputError(f"invalid decimal: {value}") from exc
    if not result.is_finite() or result < 0 or (positive and result == 0):
        raise InputError(f"invalid magnitude: {value}")
    return result


def integer(value, *, positive=False):
    if type(value) is not int or value < int(positive):
        raise InputError("invalid integer quantity or duration")
    return value


def symbol(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Z][A-Z0-9.]{0,9}", value):
        raise InputError("invalid instrument identifier")
    return value


def instant(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{3}(?:\d{3})?)?Z", value
    ):
        raise InputError("timestamps must use UTC with a Z suffix")
    return datetime.fromisoformat(value[:-1] + "+00:00").astimezone(timezone.utc)


def parse_json(payload: bytes):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise InputError(f"duplicate JSON key: {key}")
            result[key] = value
        return result

    data = json.loads(payload, object_pairs_hook=unique)
    if (
        not isinstance(data, dict)
        or type(data.get("schema_version")) is not int
        or data["schema_version"] != 1
    ):
        raise InputError("unsupported schema_version")
    return data


@dataclass(frozen=True)
class ConstituentWeight:
    symbol: str
    shares_per_unit: int


@dataclass(frozen=True)
class BasketVersion:
    version: int
    effective_at: datetime
    etf: str
    unit_shares: int
    cash_usd: Decimal
    holdings: tuple[ConstituentWeight, ...]


@dataclass(frozen=True)
class ETFQuote:
    timestamp: datetime
    bid: Decimal
    ask: Decimal
    bid_size: int
    ask_size: int

    @property
    def mid(self):
        return (self.bid + self.ask) / 2


@dataclass(frozen=True)
class Snapshot:
    at: datetime
    basket: BasketVersion
    quotes: dict[str, ETFQuote]
    last_split: dict[str, datetime]


@dataclass(frozen=True)
class Episode:
    name: str
    decision: datetime
    close: datetime
    frames: tuple[Snapshot, ...]

    def snapshot(self, at) -> Optional[Snapshot]:
        index = bisect_right([frame.at for frame in self.frames], at) - 1
        return self.frames[index] if index >= 0 else None


def parse_episode(raw, seed_basket):
    frames = []
    basket = seed_basket
    splits = {}
    for frame in raw["frames"]:
        at = instant(frame["at"])
        if (frames and at <= frames[-1].at) or at < basket.effective_at:
            raise InputError("frames must be strictly ordered after basket publication")
        if "split" in frame:
            action = frame["split"]
            name = symbol(action["symbol"])
            factor = integer(action["factor"], positive=True)
            if name not in {h.symbol for h in basket.holdings} or factor < 2:
                raise InputError("unsupported forward split")
            holdings = tuple(
                replace(h, shares_per_unit=h.shares_per_unit * factor) if h.symbol == name else h
                for h in basket.holdings
            )
            basket = replace(basket, effective_at=at, holdings=holdings, version=basket.version + 1)
            splits = {**splits, name: at}
        quotes = {}
        instruments = {basket.etf, *(h.symbol for h in basket.holdings)}
        for name, entry in frame["quotes"].items():
            if name not in instruments:
                raise InputError(f"unknown quote symbol {name}")
            quote = ETFQuote(
                instant(entry["at"]),
                number(entry["bid"], positive=True),
                number(entry["ask"], positive=True),
                integer(entry["bid_size"]),
                integer(entry["ask_size"]),
            )
            if quote.bid > quote.ask:
                raise InputError(f"crossed quote for {name}")
            quotes[name] = quote
        frames.append(Snapshot(at, basket, quotes, splits))
    decision, close = instant(raw["decision"]), instant(raw["close"])
    if not frames or decision >= close or frames[-1].at > close:
        raise InputError("invalid episode time window")
    name = raw["name"]
    if not isinstance(name, str) or not name.strip():
        raise InputError("missing episode name")
    return Episode(name, decision, close, tuple(frames))


def load_feed(path: Path):
    return parse_feed(parse_json(path.read_bytes()))


def parse_feed(data):
    try:
        meta = data["provenance"]
        if (
            meta["kind"] != "synthetic"
            or not meta["source"]
            or not meta["entitlements"]
            or "seed" not in meta
        ):
            raise InputError("expected synthetic fixture provenance")
        raw = data["basket"]
        holdings = tuple(
            ConstituentWeight(symbol(k), integer(v, positive=True))
            for k, v in raw["shares_per_unit"].items()
        )
        etf = symbol(raw["etf"])
        if not holdings or any(h.symbol == etf for h in holdings):
            raise InputError("invalid basket constituents")
        basket = BasketVersion(
            1,
            instant(raw["effective_at"]),
            etf,
            integer(raw["unit_shares"], positive=True),
            number(raw["cash_usd"]),
            holdings,
        )
        episodes = [parse_episode(row, basket) for row in data["episodes"]]
        if not episodes or len(set(e.name for e in episodes)) != len(episodes):
            raise InputError("episodes must exist and have distinct names")
        return meta, episodes
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise InputError(f"invalid feed: {exc}") from exc
