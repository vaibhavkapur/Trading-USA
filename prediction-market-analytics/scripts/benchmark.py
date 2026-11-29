"""Time the complete local data-to-report path; exclude HTML and interpreter startup."""

import json
import platform
import statistics
from time import perf_counter

from prediction_market.report import load_report


def main():
    report = load_report()
    timings = []
    for _ in range(20):
        start = perf_counter()
        load_report()
        timings.append((perf_counter() - start) * 1000)
    print(
        json.dumps(
            {
                "python": platform.python_version(),
                "machine": platform.machine(),
                "platform": platform.platform(),
                "contracts": len(report.markets),
                "quotes": sum(len(m.history) for m in report.markets),
                "repetitions": len(timings),
                "median_ms": round(statistics.median(timings), 2),
                "min_ms": round(min(timings), 2),
                "max_ms": round(max(timings), 2),
            }
        )
    )


if __name__ == "__main__":
    main()
