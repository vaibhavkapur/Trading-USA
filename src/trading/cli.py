import argparse
import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from pydantic import ValidationError

from .alpaca import read_alpaca
from .demo import demo
from .desk import Desk
from .domain import ProposalRequest, ResearchRequest
from .research import report, ticker
from .store import record
from .tools import Refusal


def parser():
    root = argparse.ArgumentParser(
        description="Research US equities and approve local paper orders"
    )
    root.add_argument("--db", type=Path, default=Path(".state/desk.sqlite"))
    commands = root.add_subparsers(dest="command", required=True)
    for name in ("research", "propose", "approve", "submit", "reconcile", "history"):
        p = commands.add_parser(name)
        p.add_argument("conversation")
        if name in ("propose", "research"):
            p.add_argument("text")
        if name == "research":
            p.add_argument("--source", choices=("replay", "alpaca"), default="replay")
        if name == "propose":
            p.add_argument("--request-id", required=True)
        if name in ("approve", "submit", "reconcile"):
            p.add_argument("proposal_hash")
    commands.add_parser("demo").add_argument(
        "--save", type=Path, metavar="NEW_DATABASE"
    )
    commands.add_parser("switch").add_argument("state", choices=("enable", "disable"))
    commands.add_parser("serve").add_argument("--port", default=8000, type=int)
    return root


def run(args):
    cmd = args.command
    if cmd == "demo":
        return demo(args.save)
    if cmd == "serve":
        import uvicorn

        from .api import create_app

        uvicorn.run(create_app(args.db), host="127.0.0.1", port=args.port)
        return
    desk = Desk(args.db)
    if cmd == "research":
        request = ResearchRequest(conversation=args.conversation, text=args.text)
        if args.source == "alpaca":
            # Keep network waits outside the local execution transaction.
            with desk.store.action(
                args.conversation, "alpaca_research", request.model_dump(mode="json")
            ):
                symbol = ticker(request)
            try:
                facts = asyncio.run(read_alpaca(symbol))
            except Refusal as exc:
                with desk.store.transaction() as db:
                    record(
                        db,
                        args.conversation,
                        datetime.now(timezone.utc),
                        "rejected",
                        {"action": "alpaca_research", "reason": str(exc)},
                    )
                raise
            result = report(symbol, facts)
            with desk.store.transaction() as db:
                record(
                    db,
                    args.conversation,
                    datetime.now(timezone.utc),
                    "alpaca_research",
                    result,
                )
            return result
        return desk.research(request)
    if cmd == "propose":
        return desk.propose(
            ProposalRequest(
                conversation=args.conversation,
                text=args.text,
                request_id=args.request_id,
            )
        )
    if cmd == "history":
        return desk.store.history(args.conversation)
    if cmd == "switch":
        return desk.switch(args.state == "enable")
    handlers = {
        "approve": desk.approve,
        "submit": desk.submit,
        "reconcile": desk.reconcile,
    }
    return handlers[cmd](args.conversation, args.proposal_hash).model_dump(mode="json")


def main():
    try:
        result = run(parser().parse_args())
        if result is not None:
            print(json.dumps(result, indent=2, sort_keys=True))
    except (ValueError, ValidationError) as exc:
        print(json.dumps({"version": 1, "error": str(exc)}), file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
