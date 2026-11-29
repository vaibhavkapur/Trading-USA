"""Run one mandate against a local tape, optionally comparing all strategies."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from replay_io import load_file, parse, simulate  # noqa: E402
from tca import Benchmark, summarize  # noqa: E402


def run(args):
    config, config_hash = load_file(args.config)
    market, market_hash = load_file(args.market)
    horizon, rows = parse(config, market, require_profile=args.strategy in ("all", "vwap"))
    strategies = ("twap", "vwap", "pov") if args.strategy == "all" else (args.strategy,)
    benchmarks = Benchmark.from_market(rows, config["max_quote_age_s"])
    results = []
    for strategy in strategies:
        events = simulate(args.core, config, strategy, horizon, rows)
        result = {"strategy": strategy, **summarize(config, events, benchmarks)}
        if args.trace:
            result["events"] = [dict(e, utc=rows[e["slot"]]["utc"]) for e in events]
        results.append(result)
    return dict(
        schema_version=1,
        mandate=config,
        config_sha256=config_hash,
        market_sha256=market_hash,
        source=market["source"],
        seed=market["seed"],
        end_utc=rows[horizon]["utc"],
        results=results,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "config/demo.json")
    parser.add_argument("--market", type=Path, default=ROOT / "fixtures/session.json")
    parser.add_argument("--core", type=Path, default=ROOT / "build/ems_core")
    parser.add_argument("--strategy", choices=["all", "twap", "vwap", "pov"], default="all")
    parser.add_argument("--trace", action="store_true", help="include event log in JSON report")
    parser.add_argument(
        "--json", action="store_true", help="emit versioned machine-readable report"
    )
    args = parser.parse_args()
    try:
        report = run(args)
    except (ValueError, OSError, OverflowError) as error:
        print(json.dumps(dict(schema_version=1, error=str(error))), file=sys.stderr)
        return 2
    if args.json or args.trace:
        print(json.dumps(report, indent=2))
    else:
        print(
            f"{report['mandate']['parent_id']}  {report['mandate']['side']} {report['mandate']['shares']} "
            f"{report['mandate']['symbol']}  {report['mandate']['start_utc']} to {report['end_utc']}"
        )
        print("Algo   Filled Complete %  Arrival bp   VWAP bp   Impact $   Shortfall $  Status")
        for row in report["results"]:
            print(
                f"{row['strategy'].upper():4} {row['filled']:8} {row['completion_pct']:>9} "
                f"{row['arrival_slippage_bps'] or 'n/a':>11} {row['vwap_slippage_bps'] or 'n/a':>9} "
                f"{row['modeled_impact_mills'] / 1000:10.3f} "
                f"{row['implementation_shortfall_usd'] or 'n/a':>13}  {row['status']}"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
