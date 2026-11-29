import argparse
import json
import sys
from datetime import UTC, datetime
from decimal import DecimalException
from pathlib import Path

import duckdb

from .databento import fetch
from .pipeline import run


def main(argv=None):
    parser = argparse.ArgumentParser(description="Historical US equity microstructure replay")
    commands = parser.add_subparsers(dest="command", required=True)
    replay = commands.add_parser("replay", help="run an offline dataset")
    replay.add_argument("--dataset", type=Path, default=Path("fixtures"))
    replay.add_argument("--config", type=Path, default=Path("config/replay.json"))
    replay.add_argument("--out", type=Path)
    historical = commands.add_parser("fetch", help="fetch one private historical XNAS.ITCH excerpt")
    for name in ("symbol", "start", "end", "budget-usd"):
        historical.add_argument("--" + name, required=True)
    historical.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "fetch":
            fetch(args.symbol, args.start, args.end, args.budget_usd, args.out)
            result = {"event": "historical_download_complete", "output": str(args.out.resolve())}
        else:
            output = args.out or Path("runs") / datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
            counts = run(args.dataset, args.config, output)
            result = {"event": "replay_complete", "output": str(output.resolve()), **counts}
        print(json.dumps(result))
        return 0
    except (OSError, ValueError, KeyError, TypeError, DecimalException, duckdb.Error) as exc:
        print(
            json.dumps({"event": "failed", "command": args.command, "error": str(exc)}),
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
