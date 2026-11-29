"""Print fixture metrics and warmed optimizer timings as versioned JSON."""

import argparse
import json
import platform
import statistics
from pathlib import Path
from time import perf_counter

import numpy
import scipy

from portfolio_manager.desk import build
from portfolio_manager.domain import canonical, load_inputs
from portfolio_manager.evaluation import benchmark_shock, scenarios, sensitivity
from portfolio_manager.optimizer import METHODS, allocate, estimate

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=30)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("repeats must be positive")
    policy, market = load_inputs(
        ROOT / "config/policy.json", ROOT / "fixtures/market.json"
    )
    snap = market.snapshot
    data = estimate(market, policy)
    rows = {}
    for method in METHODS:
        proposal = build(policy, market, snap, method, snap.as_of)
        timings = []
        for _ in range(args.repeats):
            start = perf_counter()
            allocate(data, policy, snap, method)
            timings.append((perf_counter() - start) * 1000)
        rows[method] = {
            "target": proposal.target,
            "turnover": proposal.projection.turnover,
            "fee_usd": proposal.projection.total_fees,
            "median_solve_ms": round(statistics.median(timings), 3),
            "scenarios": scenarios(market, snap, proposal.projection),
        }
    before, after = benchmark_shock(policy, market)
    print(
        json.dumps(
            json.loads(
                canonical(
                    {
                        "schema_version": 1,
                        "source_hash": market.source_hash,
                        "observations": data.observations,
                        "repeats": args.repeats,
                        "runtime": {
                            "python": platform.python_version(),
                            "numpy": numpy.__version__,
                            "scipy": scipy.__version__,
                            "machine": platform.machine(),
                            "os": platform.system(),
                        },
                        "strategies": rows,
                        "minimum_variance_sensitivity": sensitivity(
                            policy, market, snap, "minimum_variance"
                        ),
                        "benchmark_drift_before_shock": before,
                        "benchmark_drift_after_shock": after,
                    }
                )
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
