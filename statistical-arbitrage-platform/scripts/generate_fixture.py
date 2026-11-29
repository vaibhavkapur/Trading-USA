"""Rebuild the frozen synthetic tape with CPython 3.12 and the standard library."""

import hashlib
import json
import random
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
SEED = 71203
HOLIDAYS = set(
    """2023-01-02 2023-01-16 2023-02-20 2023-04-07 2023-05-29 2023-06-19
       2023-07-04 2023-09-04 2023-11-23 2023-12-25 2024-01-01 2024-01-15
       2024-02-19 2024-03-29 2024-05-27 2024-06-19 2024-07-04""".split()
)
EARLY = {"2023-07-03", "2023-11-24", "2024-07-03"}


def generate(folder: Path):
    folder.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)
    day = date(2023, 1, 2)
    market, error, independent, drift, new = 80.0, 0.0, 65.0, 0.0, 35.0
    rows = []
    while len(rows) < 400:
        day += timedelta(days=1)
        key = day.isoformat()
        if day.weekday() >= 5 or key in HOLIDAYS:
            continue
        i = len(rows)
        stress = i >= 245
        common = rng.gauss(0, 1.05)
        market += common
        error = (0.83 if stress else 0.48) * error + rng.gauss(0, 0.60)
        independent += rng.gauss(0, 0.8)
        drift += rng.gauss(0, 0.75)
        new += rng.gauss(0, 0.65)
        prices = {
            "ALFA": 10 + 1.3 * market + error,
            "BRAV": market,
            "CORR": 12 + market + drift,
            "WALK": independent,
        }
        if i <= 195:
            prices["EXIT"] = independent * 0.85 + 0.3 * drift
        if i >= 110:
            prices["LATE"] = new
        quotes = {}
        for sym, price in prices.items():
            factor = 2 if sym == "BRAV" and i >= 185 else 1
            cents = round(price * 100 / factor)
            assert cents > 0
            quotes[sym] = [
                cents,
                rng.randint(2500, 14000) * factor,
                2 if sym == "BRAV" and i == 185 else 1,
                sym == "EXIT" and i == 195,
            ]
        close = datetime.combine(
            day, time(13 if key in EARLY else 16), ZoneInfo("America/New_York")
        )
        rows.append(
            {
                "close": close.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "regime": "persistent" if stress else "fast",
                "quotes": quotes,
            }
        )
    tape = (
        "\n".join(json.dumps(row, separators=(",", ":"), sort_keys=True) for row in rows) + "\n"
    ).encode()
    (folder / "sessions.jsonl").write_bytes(tape)
    manifest = {
        "schema_version": 1,
        "seed": SEED,
        "source": "synthetic-generator-v1",
        "entitlements": "project-generated synthetic data",
        "sessions": len(rows),
        "first_close": rows[0]["close"],
        "last_close": rows[-1]["close"],
        "sha256": hashlib.sha256(tape).hexdigest(),
    }
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    generate(ROOT / "fixtures")
