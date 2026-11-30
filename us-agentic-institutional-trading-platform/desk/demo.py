from .common import require
from .research import PROMPT, finish
from .service import Desk
from .store import get


def run(directory):
    desk = Desk(directory)
    t = desk.command("proposer", "research", {"prompt": PROMPT}, "demo-research")
    t = finish(desk, t["id"])
    require(t["status"] == "completed", t.get("error", "RESEARCH_FAILED"))
    with desk.tx(False) as db:
        run = get(db, "run", t["run_id"])
    p = desk.command(
        "proposer",
        "propose",
        {"orders": run["orders"], "run_id": run["id"]},
        "demo-proposal",
    )
    a = desk.command(
        "approver",
        "approve",
        {"proposal_id": p["id"], "proposal_hash": p["proposal_hash"]},
        "scripted-review",
    )
    batch = desk.command(
        "operator",
        "submit",
        {"approval_id": a["id"], "proposal_hash": p["proposal_hash"]},
        "demo-submit",
    )
    for parent in batch["orders"]:
        require(parent["state"] == "RESERVED", "DEMO_RISK_REJECT")
        for step in range(30):
            with desk.tx(False) as db:
                o = get(db, "order", parent["id"])
            if o["state"] == "FILLED":
                break
            params = {"order_id": o["id"]}
            if not o["child"]:
                desk.command(
                    "operator",
                    "prepare",
                    params,
                    "prep-" + o["id"] + "-" + str(o["filled"]),
                )
            desk.command(
                "operator",
                "deliver",
                params,
                "send-" + o["id"] + "-" + str(o["filled"]),
            )
        else:
            raise RuntimeError("simulation exceeded its bounded schedule")
    snap = desk.snapshot()
    result = dict(
        mode="simulation",
        reviewer="scripted demo approver",
        run_id=run["id"],
        pair=run["pair"],
        holdout=run["holdout"],
        portfolio=snap["account"],
        orders=[
            {k: o[k] for k in ("id", "state", "symbol", "quantity", "filled")}
            for o in snap["order"]
        ],
        fills=len(snap["fill"]),
        reconciliation=desk.reconcile(),
        tca=[desk.tca(o["id"]) for o in batch["orders"]],
        correlation_id=p["correlation_id"],
    )
    require(result["reconciliation"]["status"] == "matched", "RECONCILIATION_BREAK")
    result["post_trade_trace"] = [
        {
            "role": "Risk explanation",
            "order_id": o["id"],
            "decision": o["decision"],
            "reference": p["correlation_id"],
        }
        for o in snap["order"]
    ] + [
        {
            "role": "Performance",
            "tool": "read_tca",
            "reference": r["parent_id"],
            "cost_x2_cents": r["cost_x2_cents"],
        }
        for r in result["tca"]
    ]
    return result
