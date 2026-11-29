"""Time the committed replay after one warm-up, excluding report rendering."""

import json
import platform
import statistics
from pathlib import Path
from time import perf_counter_ns

from tca.costs import analyze
from tca.ingest import load
from tca.report import make_report

root = Path(__file__).resolve().parents[1]
elapsed = []
for i in range(51):
    start = perf_counter_ns()
    replay = load(root / "fixtures", root / "config/replay.json")
    report = make_report(replay, analyze(replay))
    duration_ms = (perf_counter_ns() - start) / 1e6
    if i:
        elapsed.append(duration_ms)
print(
    json.dumps(
        {
            "dataset": replay.manifest["dataset"],
            "orders": len(replay.orders),
            "fills": len(replay.fills),
            "quotes": len(replay.quotes),
            "trades": len(replay.trades),
            "runs": len(elapsed),
            "median_ms": round(statistics.median(elapsed), 3),
            "python": platform.python_version(),
            "platform": platform.platform(),
        }
    )
)
