from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from .feed import D, InputError, Snapshot, integer, number, parse_json, symbol


@dataclass(frozen=True)
class Settings:
    max_age_ms: int
    max_skew_ms: int
    latency_ms: int
    fee_per_share_usd: Decimal
    slippage_bps: Decimal
    borrow_bps_year: Decimal
    funding_bps_year: Decimal
    conversion_fee_usd: Decimal
    borrowable: tuple[str, ...]

    @classmethod
    def load(cls, path):
        return cls.from_dict(parse_json(path.read_bytes()))

    @classmethod
    def from_dict(cls, data):
        raw = data.copy()
        try:
            allowed = raw.pop("borrowable")
            if not isinstance(allowed, list):
                raise InputError("borrowable must be a symbol list")
            del raw["schema_version"]
            durations = {
                k: integer(raw.pop(k)) for k in ("max_age_ms", "max_skew_ms", "latency_ms")
            }
            result = cls(
                **durations,
                **{k: number(v) for k, v in raw.items()},
                borrowable=tuple(symbol(s) for s in allowed),
            )
            if result.slippage_bps >= 10000:
                raise InputError("slippage must be below 10000 bps")
            return result
        except (TypeError, KeyError, ValueError) as exc:
            raise InputError(f"invalid settings: {exc}") from exc


class BookError(ValueError):
    def __init__(self, reason, detail):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


@dataclass(frozen=True)
class BasketValuation:
    at: datetime
    version: int
    bid: Decimal
    ask: Decimal
    mid: Decimal
    oldest_age_ms: Decimal
    skew_ms: Decimal


def milliseconds(delta: timedelta):
    return D(delta // timedelta(microseconds=1)) / 1000


def value(frame: Snapshot, at: datetime, cfg: Settings):
    if frame is None or frame.at > at:
        raise BookError("no_snapshot", at.isoformat())
    basket = frame.basket
    times = []
    for name in [basket.etf] + [h.symbol for h in basket.holdings]:
        quote = frame.quotes.get(name)
        if quote is None:
            raise BookError("missing_quote", name)
        if quote.timestamp > frame.at:
            raise BookError("future_quote", name)
        if name in frame.last_split and quote.timestamp < frame.last_split[name]:
            raise BookError("pre_split_quote", name)
        if milliseconds(at - quote.timestamp) > cfg.max_age_ms:
            raise BookError("stale_quote", name)
        times.append(quote.timestamp)
    skew = milliseconds(max(times) - min(times))
    if skew > cfg.max_skew_ms:
        raise BookError("timestamp_skew", f"{skew} ms")
    bid = ask = basket.cash_usd
    for h in basket.holdings:
        quote = frame.quotes[h.symbol]
        bid += h.shares_per_unit * quote.bid
        ask += h.shares_per_unit * quote.ask
    bid /= basket.unit_shares
    ask /= basket.unit_shares
    return BasketValuation(
        at, basket.version, bid, ask, (bid + ask) / 2, milliseconds(at - min(times)), skew
    )
