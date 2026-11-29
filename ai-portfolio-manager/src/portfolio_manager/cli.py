"""Review a synthetic rebalance, explicitly approve it, and inspect its trace."""

import argparse
import json
import os
import sqlite3
import sys
from decimal import DecimalException
from pathlib import Path
from tempfile import NamedTemporaryFile

from .dashboard import render
from .desk import Approval, PaperDesk, now_utc, read_trace
from .domain import Rejected, canonical, load_inputs
from .explanation import ranked_explanation
from .optimizer import METHODS


def save_report(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        mode="w", dir=path.parent, delete=False, encoding="utf-8"
    ) as f:
        f.write(content)
    os.replace(f.name, path)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy", type=Path, default=Path("config/policy.json"))
    parser.add_argument("--market", type=Path, default=Path("fixtures/market.json"))
    parser.add_argument("--db", type=Path, default=Path("runs/paper.sqlite"))
    cmds = parser.add_subparsers(dest="command", required=True)
    demo = cmds.add_parser(
        "demo", help="issue a proposal and write its review dashboard"
    )
    demo.add_argument("--method", choices=METHODS, default="minimum_variance")
    demo.add_argument("--dashboard", type=Path, default=Path("runs/review.html"))
    demo.add_argument(
        "--model", help="rank grounded facts with an installed local Ollama model"
    )
    approve = cmds.add_parser(
        "approve", help="approve and fill the exact reviewed proposal"
    )
    approve.add_argument("proposal_hash")
    approve.add_argument("--reviewer", required=True)
    cmds.add_parser("trace", help="print the ledger event stream as JSON lines")
    args = parser.parse_args(argv)
    try:
        if args.command != "demo" and not args.db.is_file():
            raise Rejected("paper ledger missing; run demo first")
        if args.command == "demo" and args.dashboard.resolve() in {
            p.resolve() for p in (args.db, args.policy, args.market)
        }:
            raise Rejected("dashboard output overlaps an input or ledger")
        if args.command == "trace":
            for entry in read_trace(args.db):
                print(canonical(entry))
            return 0
        policy, market = load_inputs(args.policy, args.market)
        desk = PaperDesk(args.db, policy, market)
        if args.command == "approve":
            result = desk.execute(
                Approval(args.proposal_hash, args.reviewer, now_utc())
            )
            print(json.dumps(result, indent=2))
        else:
            snap, p = desk.propose(args.method)
            explanation = ranked_explanation(p, args.model)
            save_report(args.dashboard, render(policy, market, snap, p, explanation))
            print(
                json.dumps(
                    json.loads(
                        canonical(
                            {
                                "schema_version": 1,
                                "status": "awaiting_approval"
                                if p.orders
                                else "no_trade",
                                "proposal_hash": p.proposal_hash,
                                "proposal": p,
                                "explanation": explanation,
                                "dashboard": str(args.dashboard),
                            }
                        )
                    ),
                    indent=2,
                )
            )
        return 0
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        DecimalException,
        sqlite3.Error,
    ) as exc:
        print(
            canonical({"schema_version": 1, "status": "rejected", "reason": str(exc)}),
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    sys.exit(main())
