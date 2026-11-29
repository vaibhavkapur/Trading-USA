import argparse
import asyncio
import json
import logging
from pathlib import Path

import uvicorn

from .api import create_app
from .demo import demo
from .domain import BrokerUnavailable, EngineError
from .engine import Engine


def main():
    parser = argparse.ArgumentParser(description="Local multi-broker trading engine")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("demo", help="Run the deterministic offline REST workflow")
    serve = commands.add_parser("serve", help="Start the loopback REST API")
    serve.add_argument("--data-dir", type=Path, default=Path("state"))
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument(
        "--alpaca-paper",
        action="store_true",
        help="Use the external Alpaca paper account",
    )
    args = parser.parse_args()
    if args.command == "demo":
        print(json.dumps(asyncio.run(demo()), sort_keys=True, indent=2))
        return
    logging.basicConfig(level=logging.INFO)
    try:
        engine = Engine(args.data_dir, paper=args.alpaca_paper)
    except (ValueError, EngineError, BrokerUnavailable, BlockingIOError) as exc:
        parser.exit(2, f"Could not start dispatcher: {exc}\n")
    try:
        uvicorn.run(create_app(engine), host="127.0.0.1", port=args.port)
    finally:
        engine.close()


if __name__ == "__main__":
    main()
