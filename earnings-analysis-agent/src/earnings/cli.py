"""Public CLI. JSON reports go to stdout, structured operational events to stderr."""

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

from .benchmark import benchmark
from .consensus import load_estimates
from .dashboard import dashboard
from .domain import DataError, utc
from .feed import read_feed
from .replay import replay


def fixture_root():
    # In a zipapp the distributed fixture directory is beside the executable.
    if sys.argv[0].endswith(".pyz"):
        return Path(sys.argv[0]).resolve().parent / "fixtures"
    return Path(__file__).resolve().parents[2] / "fixtures"


def log(event, **fields):
    print(json.dumps({"event": event, **fields}), file=sys.stderr)


def write_output(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as tmp:
        try:
            tmp.write(content)
            tmp.close()
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Replay point-in-time earnings disclosures.")
    cmds = parser.add_subparsers(dest="command", required=True)
    for name, help_text in [
        ("demo", "Write a self-contained HTML dashboard"),
        ("replay", "Print the versioned JSON replay"),
    ]:
        sub = cmds.add_parser(name, help=help_text)
        sub.add_argument("--fixtures", type=Path, default=fixture_root() / "replay")
        sub.add_argument("--as-of", help="Inclusive ISO timestamp with offset")
        sub.add_argument(
            "--include-amendments",
            action="store_true",
            help="Also emit separate amendment snapshots",
        )
        sub.add_argument("--consensus", type=Path, help="Local entitled estimates JSON")
        if name == "demo":
            sub.add_argument("--output", type=Path, default=Path("build/dashboard.html"))
    bench = cmds.add_parser("benchmark", help="Score the held-out labeled filings")
    bench.add_argument("--fixtures", type=Path, default=fixture_root() / "holdout")
    args = parser.parse_args(argv)
    try:
        if args.command == "benchmark":
            result = benchmark(args.fixtures)
            print(json.dumps(result, indent=2))
            score = result["cited_extraction"]
            return 0 if score["matched"] == score["expected"] == score["predicted"] else 1
        feed = read_feed(args.fixtures)
        cutoff = utc(args.as_of) if args.as_of else None
        result = replay(feed, cutoff, load_estimates(args.consensus), args.include_amendments)
        if args.command == "demo":
            source_dir = os.path.relpath(feed.root.resolve(), args.output.resolve().parent)
            write_output(args.output, dashboard(result, source_dir))
            print(args.output.resolve())
        else:
            print(json.dumps(result, indent=2))
        log(
            "replay_complete",
            releases=len(result["events"]),
            ticker=feed.ticker,
            as_of=result["as_of"],
        )
        return 0
    except (DataError, OSError) as exc:
        log("input_or_output_error", detail=str(exc))
        return 2


def run():
    raise SystemExit(main())
