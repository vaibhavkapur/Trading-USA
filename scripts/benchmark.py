"""Median and per-run wall time; includes load, modelling, evaluation and report I/O."""

import json
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as folder:
    elapsed = []
    for _ in range(3):
        start = time.perf_counter()
        subprocess.run(
            [sys.executable, "-m", "statarb.cli", "--output", str(Path(folder) / "report.json")],
            cwd=ROOT,
            stdout=subprocess.DEVNULL,
            check=True,
        )
        elapsed.append(round(time.perf_counter() - start, 3))
    print(
        json.dumps(
            {
                "python": platform.python_version(),
                "platform": platform.platform(),
                "machine": platform.machine(),
                "fresh_process_seconds": elapsed,
                "median_seconds": statistics.median(elapsed),
            },
            indent=2,
        )
    )
