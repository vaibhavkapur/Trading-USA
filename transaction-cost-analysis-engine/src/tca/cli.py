import argparse
import json
import sys
from pathlib import Path

from duckdb import Error as DuckDBError

from .costs import analyze
from .domain import DataError
from .ingest import load


def main() -> int:
    parser = argparse.ArgumentParser(description="Replay normalized USD equity orders and fills")
    commands = parser.add_subparsers(dest="action", required=True)
    demo = commands.add_parser("analyze", help="generate a reproducible offline report")
    demo.add_argument("--input", type=Path, default=Path("fixtures"))
    demo.add_argument("--config", type=Path, default=Path("config/replay.json"))
    demo.add_argument("--output", type=Path, default=Path("reports/demo"))
    serve = commands.add_parser("serve", help="serve a generated report on loopback")
    serve.add_argument("--output", type=Path, default=Path("reports/demo"))
    serve.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    try:
        if args.action == "serve":
            import uvicorn

            from .api import app_for

            if not (args.output / "index.html").is_file():
                raise DataError("report missing; run tca analyze first")
            if not 1 <= args.port <= 65535:
                raise DataError("port must be in 1..65535")
            uvicorn.run(app_for(args.output), host="127.0.0.1", port=args.port)
        else:
            from .report import make_report, publish

            replay = load(args.input, args.config)
            report = make_report(replay, analyze(replay))
            path = publish(args.output, report)
            print(
                json.dumps(
                    {
                        "event": "report_ready",
                        "dashboard": str(path),
                        "coverage": report["coverage"]["shortfall"],
                    }
                )
            )
    except (DataError, OSError, DuckDBError) as exc:
        print(json.dumps({"event": "replay_error", "message": str(exc)}), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
