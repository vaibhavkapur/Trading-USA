"""Command-line surface for the offline research desk."""

import argparse
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from .domain import ExperimentSpec, ResearchError, ResearchTicket
from .reporting import dashboard, export_audit, verify_bundle
from .store import Store
from .workflow import advance, decide, status

AS_OF = "2024-11-01T20:00:00Z"
END = "2024-11-15T21:00:00Z"
BRIEF = "Test a fixed AAPL hold after the FY2024 sales increase."


def summarize(state):
    result = {"ticket": state["ticket"]["ticket_id"], "status": status(state)}
    if "run" in state:
        result["net_pnl_cents"] = state["run"]["net_pnl_cents"]
    if "decision" in state:
        result["decision"] = state["decision"]
    return result


def parser():
    p = argparse.ArgumentParser(description="Offline hedge fund research desk")
    p.add_argument(
        "--state", type=Path, default=Path(".research"), help="directory for the journal and reports"
    )
    commands = p.add_subparsers(dest="command", required=True)
    commands.add_parser("demo", help="run two reference exposures, compare and export both")
    run = commands.add_parser("run", help="register a ticket and advance to the decision gate")
    run.add_argument("ticket")
    run.add_argument("--brief", required=True)
    run.add_argument("--as-of", default=AS_OF)
    run.add_argument("--through", default=END)
    run.add_argument("--allocation-bps", default=2500, type=int)
    run.add_argument("--fee-bps", default=10, type=int)
    run.add_argument("--capital-cents", default=1000000, type=int)
    commands.add_parser("resume", help="resume at the last checkpoint").add_argument("ticket")
    review = commands.add_parser("review", help="record an explicit human decision")
    review.add_argument("ticket")
    review.add_argument("outcome", choices=("accepted", "rejected"))
    review.add_argument("--reviewer", required=True)
    review.add_argument("--rationale", required=True)
    commands.add_parser("export", help="export an immutable audit snapshot").add_argument("ticket")
    commands.add_parser("dashboard", help="refresh the local HTML dashboard")
    commands.add_parser("verify", help="validate an exported chain and replay its experiment").add_argument(
        "bundle", type=Path
    )
    return p


def execute(args):
    if args.command == "verify":
        return verify_bundle(json.loads(args.bundle.read_text(encoding="utf8")))
    root = args.state.resolve()
    store = Store(root / "journal.sqlite3")
    with closing(store.db):
        if args.command == "demo":
            results = []
            for name, allocation in (("baseline", 2500), ("concentrated", 7500)):
                request = ResearchTicket(name, BRIEF, AS_OF, END, ExperimentSpec(allocation_bps=allocation))
                store.register(request)
                result = summarize(advance(store, name))
                result["audit"] = str(export_audit(store, name, root))
                results.append(result)
            return {"experiments": results, "dashboard": str(dashboard(store, root))}
        if args.command == "run":
            spec = ExperimentSpec(
                allocation_bps=args.allocation_bps, fee_bps=args.fee_bps, capital_cents=args.capital_cents
            )
            store.register(ResearchTicket(args.ticket, args.brief, args.as_of, args.through, spec))
            return summarize(advance(store, args.ticket))
        if args.command == "resume":
            return summarize(advance(store, args.ticket))
        if args.command == "review":
            return summarize(decide(store, args.ticket, args.outcome, args.reviewer, args.rationale))
        if args.command == "export":
            return {"audit": str(export_audit(store, args.ticket, root))}
        return {"dashboard": str(dashboard(store, root))}


def main():
    args = parser().parse_args()
    try:
        result = execute(args)
    except (
        ResearchError,
        sqlite3.Error,
        OSError,
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        AttributeError,
    ) as exc:
        print(
            json.dumps({"error": type(exc).__name__, "message": str(exc), "command": args.command}),
            file=sys.stderr,
        )
        return 1
    print(json.dumps(result, indent=2))
    return 0
