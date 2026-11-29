"""Regenerate the two synthetic excerpts from seed 41."""

import hashlib
import json
import random
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEED = 41


def generate(directory):
    rng = random.Random(SEED)
    rows = []
    for day in (12, 13):
        start = int(datetime(2025, 5, day, 13, 30, tzinfo=UTC).timestamp()) * 10**9
        for symbol, base in [("ALFA", 10000), ("BRVO", 7500)]:
            for index, venue in enumerate(["XNAS", "XNYS"]):
                sequence = 50
                for step in range(26):
                    sequence += 1
                    t = start + (step * 400 + index * 40) * 10**6
                    mid = base + step // 4 + index
                    half = (1 if day == 12 else 3) + index
                    kind = "quote"
                    payload = {
                        "bid": (mid - half) * 10**7,
                        "ask": (mid + half) * 10**7,
                        "bid_size": rng.randrange(4, 16) * 10,
                        "ask_size": rng.randrange(4, 16) * 10,
                    }
                    if step % 3 == 1:
                        kind = "trade"
                        side = ["buy", "unknown", "sell", "unknown"][step // 3 % 4]
                        px = mid + (half if side == "buy" else -half)
                        payload = {
                            "price": px * 10**7,
                            "size": rng.randint(1, 6) * 10,
                            "side": side,
                        }
                    if day == 13 and venue == "XNAS":
                        if step == 6:
                            payload["ask"] = payload["bid"]
                        if step == 8:
                            payload["ask"] = payload["bid"] - 10**7
                        if step == 11:
                            payload["bid_size"] = 0
                        if step == 13:
                            sequence += 2
                        if step in (17, 20):
                            kind, payload = ("halt" if step == 17 else "resume"), None
                    if day == 13 and venue == "XNYS" and 14 <= step <= 18:
                        sequence -= 1
                        continue
                    rows.append(
                        {
                            "schema_version": 1,
                            "ts_event": t,
                            "ts_recv": t + rng.randrange(30, 90) * 1000,
                            "instrument": symbol,
                            "venue": venue,
                            "sequence": sequence,
                            "kind": kind,
                            "payload": payload,
                        }
                    )
    rows.sort(key=lambda row: row["ts_recv"])
    data = "".join(json.dumps(row, separators=(",", ":")) + "\n" for row in rows).encode()
    (directory / "events.jsonl").write_bytes(data)
    manifest = {
        "schema_version": 1,
        "source": "synthetic",
        "entitlement": "Synthetic fixture for redistribution",
        "seed": SEED,
        "venues": ["XNAS", "XNYS"],
        "sequence_policy": "contiguous",
        "sha256": hashlib.sha256(data).hexdigest(),
        "provenance": {
            "generator": "scripts/generate_fixture.py v1",
            "clock": "UTC epoch nanoseconds",
        },
    }
    (directory / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    generate(ROOT / "fixtures")
