"""Time complete fresh offline tickets, including worker startup and audit replay."""

import json
import platform
import statistics
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from research.cli import execute, parser


def benchmark(count=10):
    durations = []
    for _ in range(count):
        with tempfile.TemporaryDirectory() as directory:

            def command(*args):
                return execute(parser().parse_args(["--state", directory, *args]))

            start = time.perf_counter()
            demo = command("demo")
            for case in demo["experiments"]:
                command("verify", case["audit"])
            durations.append((time.perf_counter() - start) * 1000)
    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "trials": count,
        "median_ms": round(statistics.median(durations), 1),
        "min_ms": round(min(durations), 1),
        "max_ms": round(max(durations), 1),
    }


if __name__ == "__main__":
    print(json.dumps(benchmark(), indent=2))
