"""Public spot feed decoders. All normalized sizes are absolute integer lots."""

import re
from calendar import timegm
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation, localcontext
from typing import Optional, Tuple, Union


class FeedError(ValueError):
    """This connection is unusable until a fresh snapshot."""


def decimal_value(value):
    if not isinstance(value, (str, int, Decimal)) or isinstance(value, bool):
        raise FeedError("invalid_decimal")
    try:
        d = Decimal(value)
    except InvalidOperation as exc:
        raise FeedError("invalid_decimal") from exc
    if not d.is_finite() or abs(d.adjusted()) > 24 or len(d.as_tuple().digits) > 24:
        raise FeedError("decimal_out_of_range")
    return d


@dataclass(frozen=True)
class Instrument:
    tick: Decimal
    lot: Decimal

    def __post_init__(self):
        if self.tick <= 0 or self.lot <= 0:
            raise FeedError("invalid_instrument")

    @staticmethod
    def units(value, step, allow_zero=False):
        with localcontext() as ctx:
            ctx.prec = 64
            count, remainder = divmod(decimal_value(value), step)
        if remainder or not (0 if allow_zero else 1) <= count <= 10**15:
            raise FeedError("off_grid_or_out_of_range")
        return int(count)


@dataclass(frozen=True)
class Level:
    side: str
    price: int
    lots: int
    price_text: str
    qty_text: str


@dataclass(frozen=True)
class BookUpdate:
    snapshot: bool
    levels: Tuple[Level, ...]
    checksum: Optional[int] = None


@dataclass(frozen=True)
class Trade:
    maker: str
    price: int
    lots: int
    exchange_ms: Optional[int] = None


def exchange_time(value):
    if value is None:
        return None
    match = re.fullmatch(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,9}))?Z", value)
    if not match:
        raise FeedError("invalid_trade_time")
    try:
        second = datetime.fromisoformat(match[1])
    except ValueError as exc:
        raise FeedError("invalid_trade_time") from exc
    return integer(
        timegm(second.timetuple()) * 1000 + int(((match[2] or "") + "000")[:3]),
        "invalid_trade_time",
    )


def integer(value, reason):
    if type(value) is not int or not 0 <= value < 2**63:
        raise FeedError(reason)
    return value


class Decoder:
    def __init__(self, venue, instrument):
        if venue not in ("coinbase", "kraken"):
            raise FeedError("unknown_venue")
        self.venue = venue
        self.grid = instrument
        self.sequence = {}

    def level(self, side, price, qty):
        p, q = decimal_value(price), decimal_value(qty)
        return Level(
            side,
            self.grid.units(p, self.grid.tick),
            self.grid.units(q, self.grid.lot, True),
            format(p, "f"),
            format(q, "f"),
        )

    def trade(self, maker, price, qty, timestamp):
        return Trade(
            maker,
            self.grid.units(price, self.grid.tick),
            self.grid.units(qty, self.grid.lot),
            exchange_time(timestamp),
        )

    def decode(self, frame) -> list[Union[BookUpdate, Trade]]:
        try:
            return self.coinbase(frame) if self.venue == "coinbase" else self.kraken(frame)
        except (KeyError, TypeError, AttributeError, IndexError) as exc:
            raise FeedError("malformed_frame") from exc

    def coinbase(self, frame):
        if frame.get("type") == "error":
            raise FeedError("subscription_error")
        channel = frame["channel"]
        if channel in ("subscriptions", "heartbeats"):
            return []
        if channel not in ("l2_data", "market_trades"):
            raise FeedError("unexpected_channel")
        seq = integer(frame["sequence_num"], "invalid_sequence")
        if channel in self.sequence and seq != self.sequence[channel] + 1:
            raise FeedError("sequence_gap")
        self.sequence[channel] = seq
        events = []
        for batch in frame["events"]:
            snapshot = {"snapshot": True, "update": False}[batch["type"]]
            if channel == "l2_data":
                if batch["product_id"] != "BTC-USD":
                    raise FeedError("wrong_product")
                levels = tuple(
                    self.level(
                        {"bid": "B", "offer": "A", "ask": "A"}[u["side"]],
                        u["price_level"],
                        u["new_quantity"],
                    )
                    for u in batch["updates"]
                )
                events.append(BookUpdate(snapshot, levels))
            elif not snapshot:
                for t in batch["trades"]:
                    if t["product_id"] != "BTC-USD":
                        raise FeedError("wrong_product")
                    events.append(
                        self.trade(
                            {"BUY": "B", "SELL": "A"}[t["side"]],
                            t["price"],
                            t["size"],
                            t.get("time"),
                        )
                    )
        return events

    def kraken(self, frame):
        if frame.get("success") is False:
            raise FeedError("subscription_error")
        if frame.get("method") == "subscribe" or frame.get("channel") in ("heartbeat", "status"):
            return []
        channel = frame["channel"]
        if channel not in ("book", "trade"):
            raise FeedError("unexpected_channel")
        snapshot = {"snapshot": True, "update": False}[frame["type"]]
        events = []
        for row in frame["data"]:
            if row["symbol"] != "BTC/USD":
                raise FeedError("wrong_product")
            if channel == "book":
                levels = tuple(
                    self.level(side, u["price"], u["qty"])
                    for key, side in (("bids", "B"), ("asks", "A"))
                    for u in row.get(key, [])
                )
                events.append(
                    BookUpdate(snapshot, levels, integer(row["checksum"], "invalid_checksum"))
                )
            elif not snapshot:
                events.append(
                    self.trade(
                        {"buy": "A", "sell": "B"}[row["side"]],
                        row["price"],
                        row["qty"],
                        row.get("timestamp"),
                    )
                )
        return events


def subscription(venue):
    if venue == "coinbase":
        return "wss://advanced-trade-ws.coinbase.com", [
            {"type": "subscribe", "product_ids": ["BTC-USD"], "channel": ch}
            for ch in ("level2", "market_trades", "heartbeats")
        ]
    if venue == "kraken":
        return "wss://ws.kraken.com/v2", [
            {
                "method": "subscribe",
                "params": {"channel": "book", "symbol": ["BTC/USD"], "depth": 10, "snapshot": True},
            },
            {
                "method": "subscribe",
                "params": {"channel": "trade", "symbol": ["BTC/USD"], "snapshot": False},
            },
        ]
    raise FeedError("unknown_venue")
