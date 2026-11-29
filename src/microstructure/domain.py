"""Version 1 input contracts. Prices are integer billionths of a USD."""

import hashlib
import json
import re
from dataclasses import dataclass, fields
from datetime import UTC, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

MS = 1_000_000
USD = 1_000_000_000
NY = ZoneInfo("America/New_York")


class DataError(ValueError):
    """Observable input or replay failure."""


def integer(value, name, minimum=0):
    if type(value) is not int or not minimum <= value < 2**63 - 1:
        raise DataError(f"invalid {name}: {value!r}")
    return value


def token(value, name):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,40}", value):
        raise DataError(f"invalid {name}")
    return value


@dataclass(frozen=True)
class Quote:
    bid: int
    ask: int
    bid_size: int
    ask_size: int

    def __post_init__(self):
        for field in fields(self):
            integer(getattr(self, field.name), field.name)

    @property
    def status(self):
        if min(self.bid, self.ask, self.bid_size, self.ask_size) == 0:
            return "zero_depth"
        if self.bid > self.ask:
            return "crossed"
        return "locked" if self.bid == self.ask else "ok"


@dataclass(frozen=True)
class Trade:
    price: int
    size: int
    side: str

    def __post_init__(self):
        integer(self.price, "price", 1)
        integer(self.size, "size", 1)
        if self.side not in ("buy", "sell", "unknown"):
            raise DataError("side must be buy, sell or unknown")


@dataclass(frozen=True)
class MarketEvent:
    ts_event: int
    ts_recv: int
    instrument: str
    venue: str
    sequence: int
    kind: str
    payload: Quote | Trade | None
    source_sequence: int | None = None

    @property
    def session(self):
        local = datetime.fromtimestamp(self.ts_event // USD, UTC).astimezone(NY)
        if local.weekday() >= 5 or not time(9, 30) <= local.time() < time(16):
            raise DataError("outside supported US regular session")
        return local.date().isoformat()


@dataclass(frozen=True)
class DatasetManifest:
    schema_version: int
    source: str
    entitlement: str
    seed: int | None
    venues: list[str]
    sequence_policy: str
    sha256: str
    provenance: dict

    def __post_init__(self):
        if type(self.schema_version) is not int or self.schema_version != 1:
            raise DataError("unsupported manifest version")
        if (
            self.source not in ("synthetic", "databento")
            or not isinstance(self.entitlement, str)
            or not self.entitlement.strip()
        ):
            raise DataError("missing provenance or unsupported source")
        if not isinstance(self.provenance, dict) or not self.provenance:
            raise DataError("expected source provenance")
        if self.source == "synthetic":
            integer(self.seed, "seed")
        if self.sequence_policy not in ("contiguous", "observed"):
            raise DataError("unknown sequence policy")
        if (
            not isinstance(self.venues, list)
            or not self.venues
            or len(set(self.venues)) != len(self.venues)
        ):
            raise DataError("expected distinct venues")
        for venue in self.venues:
            token(venue, "venue")
            if venue == "COMPOSITE":
                raise DataError("reserved venue name")
        if not re.fullmatch(r"[0-9a-f]{64}", self.sha256):
            raise DataError("invalid sha256")


@dataclass(frozen=True)
class Settings:
    schema_version: int
    window_ms: int
    max_quote_age_ms: int
    horizons_ms: list[int]

    def __post_init__(self):
        if type(self.schema_version) is not int or self.schema_version != 1:
            raise DataError("unsupported settings version")
        integer(self.window_ms, "window_ms", 1)
        integer(self.max_quote_age_ms, "max_quote_age_ms", 1)
        if not self.horizons_ms or self.horizons_ms != sorted(set(self.horizons_ms)):
            raise DataError("expected unique increasing horizons")
        for h in self.horizons_ms:
            integer(h, "horizon_ms", 1)


def decode(row):
    row = dict(row)
    version = row.pop("schema_version")
    if type(version) is not int or version != 1:
        raise DataError("unsupported event version")
    raw = row.pop("payload")
    kind = row["kind"]
    if kind == "quote":
        payload = Quote(**raw)
    elif kind == "trade":
        payload = Trade(**raw)
    elif kind in ("halt", "resume", "gap") and raw is None:
        payload = None
    else:
        raise DataError(f"unknown event or unexpected payload: {kind}")
    event = MarketEvent(payload=payload, **row)
    integer(event.ts_event, "ts_event")
    integer(event.ts_recv, "ts_recv")
    integer(event.sequence, "sequence")
    if event.source_sequence is not None:
        integer(event.source_sequence, "source_sequence")
    token(event.venue, "venue")
    token(event.instrument, "instrument")
    return event


def read_dataset(directory: Path):
    manifest = DatasetManifest(**json.loads((directory / "manifest.json").read_text()))
    raw = (directory / "events.jsonl").read_bytes()
    if hashlib.sha256(raw).hexdigest() != manifest.sha256:
        raise DataError("event file checksum mismatch")
    events = []
    for i, line in enumerate(raw.splitlines(), 1):
        try:
            event = decode(json.loads(line))
            if event.venue not in manifest.venues:
                raise DataError("undeclared venue")
            _ = event.session
            events.append(event)
        except (KeyError, ValueError, TypeError, OverflowError) as exc:
            raise DataError(f"events.jsonl line {i}: {exc}") from exc
    if not events:
        raise DataError("empty dataset")
    # Ties use capture order, then venue and stream sequence for determinism.
    events.sort(key=lambda e: (e.ts_event, e.ts_recv, e.venue, e.sequence))
    return manifest, events
