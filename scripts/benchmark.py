"""Measure fresh-store end-to-end fixture demos, including CLI startup and reproduction."""

import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    elapsed = []
    for _ in range(10):
        with tempfile.TemporaryDirectory() as store:
            start = time.perf_counter()
            subprocess.run(
                [sys.executable, "-m", "quantbt", "--store", store, "demo"],
                check=True,
                cwd=ROOT,
                env={**os.environ, "PYTHONPATH": "src"},
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            elapsed.append((time.perf_counter() - start) * 1000)
    print(
        json.dumps(
            {
                "fixture": "synthetic-us-equity-v1",
                "sessions": 19,
                "trials": len(elapsed),
                "python": platform.python_version(),
                "platform": platform.platform(),
                "unit": "ms",
                "min": min(elapsed),
                "median": statistics.median(elapsed),
                "max": max(elapsed),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
