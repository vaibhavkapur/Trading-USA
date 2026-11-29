import argparse
import json
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

import duckdb
import httpx
import uvicorn

from .app import create_app, dashboard
from .kalshi import CatalogError, catalog
from .report import load_report


def save_html(path: Path, html: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        mode="w", dir=path.parent, encoding="utf-8", delete=False
    ) as temp:
        temp_path = Path(temp.name)
        try:
            temp.write(html)
            temp.close()
            temp_path.replace(path)
        finally:
            temp_path.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only event contract analytics")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("demo", "report", "serve"):
        cmd = commands.add_parser(name)
        cmd.add_argument("--fixture", type=Path)
        cmd.add_argument("--config", type=Path)
        if name == "demo":
            cmd.add_argument(
                "--output", type=Path, default=Path("output/dashboard.html")
            )
        if name == "serve":
            cmd.add_argument("--port", type=int, default=8000)
    remote = commands.add_parser(
        "demo-catalog", help="query the Kalshi demo catalog (network)"
    )
    remote.add_argument("series")
    remote.add_argument("--max-pages", type=int, default=5)
    remote.add_argument("--cursor", default="")
    args = parser.parse_args()
    try:
        if args.command == "demo-catalog":
            with httpx.Client(timeout=10, trust_env=False) as client:
                result = catalog(client, args.series, args.max_pages, args.cursor)
            print(result.model_dump_json(indent=2))
            return 0
        report = load_report(args.fixture, args.config)
        if args.command == "report":
            print(report.model_dump_json(indent=2))
        elif args.command == "demo":
            save_html(args.output, dashboard(report))
            e = report.evaluation
            print(
                json.dumps(
                    {
                        "event": "dashboard_written",
                        "path": str(args.output),
                        "scored": e.scored,
                        "contracts": e.contracts,
                        "brier_score": e.brier_score,
                        "log_loss": e.log_loss,
                    }
                )
            )
        else:
            uvicorn.run(create_app(report), host="127.0.0.1", port=args.port)
    except (OSError, ValueError, CatalogError, duckdb.Error) as exc:
        print(
            json.dumps(
                {"event": "command_failed", "command": args.command, "error": str(exc)}
            ),
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
