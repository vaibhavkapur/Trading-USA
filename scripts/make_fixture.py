"""Rebuild the authored dislocations. There is no random sampling."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def episode(
    name, minute, start, arrival, *, short_depth=False, stale=False, skew=False, split=False
):
    origin = datetime(2025, 1, 6, 15, minute, tzinfo=timezone.utc)

    def stamp(ms):
        return (
            (origin + timedelta(milliseconds=ms))
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z")
        )

    def frame(ms, prices, *, closing=False):
        a = ("29.99", "30.01") if closing and split else ("59.98", "60.02")
        bet = ("79.48", "79.52") if closing and short_depth else ("77.98", "78.02")
        if closing and short_depth:
            prices = ("100.74", "100.76")
        quotes = {}
        for instrument, (bid, ask) in zip(("SYN", "ALP", "BET"), (prices, a, bet)):
            age = 1200 if stale else 180 if skew else 0
            timestamp = stamp(ms - age if ms == 0 and instrument == "BET" else ms)
            quotes[instrument] = dict(at=timestamp, bid=bid, ask=ask, bid_size=400, ask_size=400)
        if short_depth and ms == 200:
            quotes["BET"]["ask_size"] = 15
        row = {"at": stamp(ms), "quotes": quotes}
        if closing and split:
            row["split"] = {"symbol": "ALP", "factor": 2}
        return row

    # Arrival book persists until a later update removes the dislocation.
    return dict(
        name=name,
        decision=stamp(0),
        close=stamp(60000),
        frames=[
            frame(0, start),
            frame(200, arrival),
            frame(500, ("99.99", "100.01")),
            frame(60000, ("99.99", "100.01"), closing=True),
        ],
    )


def fixture():
    premium = ("100.38", "100.42")
    discount = ("99.63", "99.67")
    return dict(
        schema_version=1,
        provenance=dict(
            kind="synthetic",
            source="scripts/make_fixture.py",
            entitlements="original artificial quotes, unrestricted project use",
            seed=None,
        ),
        basket=dict(
            etf="SYN",
            effective_at="2025-01-06T14:30:00Z",
            unit_shares=100,
            cash_usd="100",
            shares_per_unit={"ALP": 100, "BET": 50},
        ),
        episodes=[
            episode("Thin premium", 0, ("100.04", "100.08"), premium),
            episode("Premium creation", 2, premium, ("100.31", "100.35"), split=True),
            episode("Discount redemption", 4, discount, discount),
            episode("Partial hedge", 6, premium, premium, short_depth=True),
            episode("Gap closed in transit", 8, premium, ("99.99", "100.01")),
            episode("Stale constituent", 10, premium, premium, stale=True),
            episode("Unsynchronized book", 12, premium, premium, skew=True),
        ],
    )


if __name__ == "__main__":
    (ROOT / "fixtures/session.json").write_text(json.dumps(fixture(), indent=2) + "\n")
