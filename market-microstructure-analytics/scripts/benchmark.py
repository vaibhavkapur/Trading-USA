"""Measure the replay and horizon joins on independent synthetic symbol streams."""

import argparse
import json
import platform
import statistics
import time
from dataclasses import replace
from pathlib import Path

from microstructure.domain import Settings, read_dataset
from microstructure.features import replay
from microstructure.outcomes import label_trades

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--copies", type=int, default=64)
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args()
    if min(args.copies, args.repeats) < 1:
        parser.error("copies and repeats must be positive")
    manifest, source = read_dataset(ROOT / "fixtures")
    cfg = Settings(**json.loads((ROOT / "config/replay.json").read_text()))
    events = [
        replace(e, instrument=f"{e.instrument}.{i}") for e in source for i in range(args.copies)
    ]

    def measure():
        start = time.perf_counter()
        rows, _ = replay(events, manifest, cfg)
        outcomes = label_trades(rows, cfg.horizons_ms)
        return time.perf_counter() - start, len(rows), len(outcomes)

    measure()
    samples = []
    for _ in range(args.repeats):
        elapsed, features, labels = measure()
        samples.append(elapsed)
    print(
        json.dumps(
            {
                "schema_version": 1,
                "fixture_sha256": manifest.sha256,
                "seed": manifest.seed,
                "copies": args.copies,
                "events": len(events),
                "feature_rows": features,
                "label_rows": labels,
                "repeats": args.repeats,
                "seconds": samples,
                "median_seconds": statistics.median(samples),
                "median_events_per_second": len(events) / statistics.median(samples),
                "machine": platform.machine(),
                "system": platform.platform(),
                "python": platform.python_version(),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
