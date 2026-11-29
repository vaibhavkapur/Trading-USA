"""Validate each batch before publishing a complete book to the replay core."""

import heapq
import json
import zlib
from dataclasses import dataclass
from pathlib import Path

from .feeds import BookUpdate, Decoder, FeedError, Instrument, decimal_value, integer


def checksum(bids, asks):
    pieces = []
    for levels, reverse in ((asks, False), (bids, True)):
        for price in sorted(levels, reverse=reverse)[:10]:
            level = levels[price]
            pieces.extend(
                s.replace(".", "").lstrip("0") for s in (level.price_text, level.qty_text)
            )
    return zlib.crc32("".join(pieces).encode("ascii"))


@dataclass(frozen=True)
class Session:
    venue: str
    product: str
    instrument: Instrument
    source: str
    regime: str
    entitlement: str
    seed: object

    @classmethod
    def parse(cls, obj):
        if obj["schema_version"] != 1 or obj["product"] != "BTC/USD":
            raise ValueError("unsupported session version or product")
        if obj["source"] not in ("synthetic", "public_capture") or not obj["entitlement"]:
            raise ValueError("missing provenance")
        return cls(
            obj["venue"],
            obj["product"],
            Instrument(decimal_value(obj["tick_usd"]), decimal_value(obj["lot_btc"])),
            obj["source"],
            obj["regime"],
            obj["entitlement"],
            obj["seed"],
        )


class Book:
    def __init__(self, venue):
        self.venue = venue
        self.bids = {}
        self.asks = {}

    def apply(self, update):
        if not update.snapshot and not self.bids:
            raise FeedError("snapshot_required")
        bids = {} if update.snapshot else self.bids.copy()
        asks = {} if update.snapshot else self.asks.copy()
        for level in update.levels:
            side = bids if level.side == "B" else asks
            if level.lots:
                side[level.price] = level
            else:
                side.pop(level.price, None)
        if self.venue == "kraken":
            bids = {p: bids[p] for p in sorted(bids, reverse=True)[:10]}
            asks = {p: asks[p] for p in sorted(asks)[:10]}
            if checksum(bids, asks) != update.checksum:
                raise FeedError("checksum_mismatch")
        if not bids or not asks or max(bids) >= min(asks):
            raise FeedError("empty_or_crossed_book")
        self.bids, self.asks = bids, asks

    def wire(self, ts):
        def levels(side, prices):
            return ",".join(f"{p}:{side[p].lots}" for p in prices)

        bids = levels(self.bids, heapq.nlargest(10, self.bids))
        asks = levels(self.asks, heapq.nsmallest(10, self.asks))
        return f"{ts} book {bids} {asks}"


class Stream:
    def __init__(self, session, stale_ms):
        self.session = session
        self.stale_ms = stale_ms
        self.last_ts = -1
        self.reset()

    def reset(self):
        self.book = Book(self.session.venue)
        self.decoder = Decoder(self.session.venue, self.session.instrument)
        self.last_book = None

    def ingest(self, record):
        ts = integer(record["ts_ms"], "invalid_timestamp")
        if ts < self.last_ts:
            raise ValueError("receive timestamp regressed")
        self.last_ts = ts
        output = []
        if self.last_book is not None and ts - self.last_book > self.stale_ms:
            output.append(f"{self.last_book + self.stale_ms + 1} reset stale_feed")
            self.reset()
        if "disconnect" in record:
            self.reset()
            return output + [f"{ts} reset disconnect"]
        validated = []
        try:
            frame = record["frame"]
            if isinstance(frame, str):
                frame = json.loads(frame, parse_float=str)
            for event in self.decoder.decode(frame):
                if isinstance(event, BookUpdate):
                    replacing = self.last_book is not None and event.snapshot
                    self.book.apply(event)
                    if replacing:
                        validated.append(f"{ts} reset new_snapshot")
                    validated.append(self.book.wire(ts))
                    self.last_book = ts
                elif self.last_book is not None:
                    if event.exchange_ms is None and self.session.source == "public_capture":
                        raise FeedError("missing_trade_time")
                    execution = ts if event.exchange_ms is None else event.exchange_ms
                    validated.append(
                        f"{ts} trade {event.maker} {event.price} {event.lots} {execution}"
                    )
        except (FeedError, json.JSONDecodeError) as exc:
            self.reset()
            reason = str(exc) if isinstance(exc, FeedError) else "malformed_json"
            return output + [f"{ts} reset {reason}"]
        return output + (validated or [f"{ts} clock"])


def load_tape(path, stale_ms):
    with Path(path).open() as f:
        meta = json.loads(f.readline())
        stream = Stream(Session.parse(meta), stale_ms)
        wire = []
        for line_no, line in enumerate(f, 2):
            try:
                wire.extend(stream.ingest(json.loads(line, parse_float=str)))
            except (TypeError, ValueError, KeyError) as exc:
                raise ValueError(f"{path}:{line_no}: {exc}") from exc
    if not any(" book " in s for s in wire):
        detail = next((s for s in reversed(wire) if " reset " in s), "snapshot_required")
        raise ValueError(f"no valid snapshot in tape ({detail})")
    return meta, wire
