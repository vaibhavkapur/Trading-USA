"""Verified session tape. Prices and monetary accounting use integer US cents."""

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


class ResearchError(ValueError):
    """An input or replay invariant failed. The experiment cannot be published."""


@dataclass(frozen=True)
class Quote:
    cents: int
    volume: int
    split: int
    factor: int
    terminal: bool

    @property
    def adjusted(self) -> float:
        return self.cents * self.factor / 100


@dataclass(frozen=True)
class Session:
    close: datetime
    regime: str
    quotes: dict[str, Quote]


@dataclass(frozen=True)
class UniverseSnapshot:
    as_of: datetime
    symbols: tuple[str, ...]


def snapshot(session: Session) -> UniverseSnapshot:
    return UniverseSnapshot(
        session.close, tuple(sorted(k for k, q in session.quotes.items() if not q.terminal))
    )


def load_tape(folder: Path) -> tuple[dict, list[Session]]:
    manifest = json.loads((folder / "manifest.json").read_text())
    tape = (folder / "sessions.jsonl").read_bytes()
    if not isinstance(manifest, dict) or not {
        "schema_version",
        "source",
        "seed",
        "entitlements",
        "sessions",
        "first_close",
        "last_close",
        "sha256",
    }.issubset(manifest):
        raise ResearchError("incomplete fixture manifest")
    if type(manifest["seed"]) is not int or not manifest["entitlements"]:
        raise ResearchError("invalid fixture provenance")
    if manifest["schema_version"] != 1 or manifest["source"] != "synthetic-generator-v1":
        raise ResearchError("unsupported tape schema or provenance")
    if hashlib.sha256(tape).hexdigest() != manifest["sha256"]:
        raise ResearchError("fixture checksum mismatch")
    sessions = []
    factors: dict[str, int] = {}
    retired: set[str] = set()
    active: set[str] = set()
    for line in tape.splitlines():
        row = json.loads(line)
        if (
            not isinstance(row, dict)
            or not isinstance(row.get("quotes"), dict)
            or not isinstance(row.get("regime"), str)
            or not row["regime"]
        ):
            raise ResearchError("invalid session schema")
        stamp = datetime.strptime(row["close"], "%Y-%m-%dT%H:%M:%S%z")
        if not row["close"].endswith("Z") or (
            sessions and stamp.date() <= sessions[-1].close.date()
        ):
            raise ResearchError("expected increasing UTC sessions")
        quotes = {}
        for symbol, values in row["quotes"].items():
            cents, volume, split, terminal = values
            if (
                symbol in retired
                or any(type(n) is not int for n in (cents, volume, split))
                or min(cents, split) <= 0
                or volume < 0
                or type(terminal) is not bool
            ):
                raise ResearchError(f"invalid quote for {symbol} at {stamp}")
            factors[symbol] = factors.get(symbol, 1) * split
            quotes[symbol] = Quote(cents, volume, split, factors[symbol], terminal)
            if terminal:
                retired.add(symbol)
        if active - quotes.keys() or not quotes:
            raise ResearchError(f"missing active quote at {stamp}")
        active = quotes.keys() - retired
        sessions.append(Session(stamp, row["regime"], quotes))
    if (
        not sessions
        or len(sessions) != manifest["sessions"]
        or sessions[0].close != datetime.fromisoformat(manifest["first_close"])
        or sessions[-1].close != datetime.fromisoformat(manifest["last_close"])
    ):
        raise ResearchError("fixture coverage mismatch")
    return manifest, sessions
