import argparse
from datetime import date
import json
import logging
import os
from pathlib import Path
import sqlite3
import sys

from .domain import ResearchError, utc
from .edgar import Edgar
from .report import evidence, generate, local_selector, markdown, validate
from .service import SAMPLES, build_index
from .sync import atomic_write, snapshot


def parser():
    cli = argparse.ArgumentParser(description="Point-in-time SEC filing research")
    sub = cli.add_subparsers(dest="command", required=True)
    demo = sub.add_parser("demo", help="Generate a dated offline sample brief")
    demo.add_argument("--company", choices=SAMPLES, default="MRDN")
    sync = sub.add_parser("sync", help="Download a bounded read-only SEC snapshot")
    sync.add_argument("company")
    sync.add_argument("--as-of", required=True)
    sync.add_argument("--limit", type=int, default=6)
    sync.add_argument("--cache", type=Path, default=Path(".research/cache.sqlite"))
    sync.add_argument("--output", type=Path, required=True)
    report = sub.add_parser("report", help="Generate a validated brief")
    search = sub.add_parser("search", help="Retrieve matching source passages")
    fact = sub.add_parser(
        "fact", help="Look up a fact by concept, unit and exact period"
    )
    check = sub.add_parser("validate", help="Replay a JSON brief against its snapshot")
    for cmd in (report, search, fact, check):
        cmd.add_argument("company")
        cmd.add_argument("--as-of", required=True)
        cmd.add_argument("--snapshot", type=Path)
    for cmd in (demo, report):
        cmd.add_argument("--format", choices=["markdown", "json"], default="markdown")
        cmd.add_argument("--output", type=Path)
        cmd.add_argument("--model", help="Opt in to an installed local Ollama model")
    for cmd in (report, fact, check):
        cmd.add_argument("--unit", default="USD")
    search.add_argument("question")
    fact.add_argument("concept")
    fact.add_argument("--start", type=date.fromisoformat, help="Omit for instant facts")
    fact.add_argument("--end", required=True, type=date.fromisoformat)
    check.add_argument("file", type=Path)
    return cli


def main(argv=None):
    args = parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    try:
        if args.command == "sync":
            if args.cache.resolve() == args.output.resolve():
                raise ResearchError("Use separate paths for cache and snapshot")
            with Edgar(args.cache, os.getenv("SEC_USER_AGENT", "")) as client:
                result = snapshot(client, args.company, utc(args.as_of), args.limit)
            atomic_write(args.output, json.dumps(result, indent=2) + "\n")
            return 0
        cutoff = SAMPLES[args.company][1] if args.command == "demo" else args.as_of
        index = build_index(args.company, cutoff, getattr(args, "snapshot", None))
        if args.command == "validate":
            validate(json.loads(args.file.read_bytes()), index, args.unit)
            result = {"valid": True, "schema_version": 1}
        elif args.command == "search":
            result = {
                "schema_version": 1,
                "matches": [
                    dict(id=c.id, **evidence(index, c.id))
                    for c in index.search(args.question)
                ],
            }
        elif args.command == "fact":
            found = index.fact(args.concept, args.unit, args.start, args.end)
            result = {
                "schema_version": 1,
                "fact": dict(id=found.id, **evidence(index, found.id))
                if found
                else None,
            }
        else:
            result = generate(
                index,
                getattr(args, "unit", "USD"),
                local_selector(args.model) if args.model else None,
            )
        output = (
            markdown(result)
            if getattr(args, "format", None) == "markdown"
            else json.dumps(result, indent=2) + "\n"
        )
        path = getattr(args, "output", None)
        if path:
            atomic_write(path, output)
        else:
            sys.stdout.write(output)
        return 0
    except (
        ResearchError,
        OSError,
        sqlite3.Error,
        UnicodeError,
        json.JSONDecodeError,
    ) as exc:
        print(
            json.dumps({"event": "research_error", "message": str(exc)}),
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    sys.exit(main())
