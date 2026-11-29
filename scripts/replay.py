"""Run one mandate against a local tape, optionally comparing all strategies."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from replay_io import load_file, parse, simulate  # noqa: E402


def run(args):
    config, config_hash = load_file(args.config)
    market, market_hash = load_file(args.market)
    horizon, rows = parse(config, market)
    strategies = ("twap", "vwap", "pov") if args.strategy == "all" else (args.strategy,)
    results = []
    for strategy in strategies:
        events = simulate(args.core, config, strategy, horizon, rows)
        last = events[-1]
        result = dict(
            strategy=strategy,
            status=last["status"],
            filled=last["filled"],
            unfilled=last["available"],
        )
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
        for row in report["results"]:
            print(
                f"{row['strategy'].upper():4}  {row['filled']}/{report['mandate']['shares']} shares  {row['status']}"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
