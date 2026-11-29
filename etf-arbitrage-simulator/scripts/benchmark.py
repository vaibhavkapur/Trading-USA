"""Warm in-memory baseline for the seven-episode base replay."""

import argparse
import json
import platform
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from etf_arb.feed import load_feed  # noqa: E402
from etf_arb.ledger import run_episode  # noqa: E402
from etf_arb.model import Settings  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iterations", type=int, default=200)
    args = parser.parse_args()
    if args.iterations < 1:
        parser.error("iterations must be positive")
    _, episodes = load_feed(ROOT / "fixtures/session.json")
    settings = Settings.load(ROOT / "config/base.json")
    for episode in episodes:
        run_episode(episode, settings)
    samples = []
    for _ in range(args.iterations):
        start = time.perf_counter_ns()
        for episode in episodes:
            run_episode(episode, settings)
        samples.append((time.perf_counter_ns() - start) / 1e6)
    print(
        json.dumps(
            {
                "python": platform.python_version(),
                "system": platform.platform(),
                "machine": platform.machine(),
                "episodes": len(episodes),
                "iterations": len(samples),
                "median_ms_per_session": statistics.median(samples),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
