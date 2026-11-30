"""Cross-check the flagship's postings against independent sibling implementations."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from .common import HOME, INITIAL_CASH, require, worker


def independent_checks(desk):
    snap = desk.snapshot()
    with TemporaryDirectory() as tmp:
        db = Path(tmp) / "replay.sqlite"

        def oms(op, *args, body=None):
            raw = worker(
                "institutional-order-management-system",
                ["target/release/institutional-oms", db, op, *args],
                stdin=body,
            )
            return json.loads(raw) if raw.strip() else None

        for o in snap["order"]:
            if o["state"] == "RISK_REJECTED":
                continue
            oid = o["id"]

            def command(key, version, body):
                oms(
                    "command",
                    body=dict(
                        schema_version=1,
                        client_key=key,
                        order_id=oid,
                        expected_version=version,
                        command=body,
                    ),
                )
                oms("worker")

            command(
                "new-" + oid,
                0,
                dict(
                    kind="submit",
                    symbol=o["symbol"],
                    side=o["side"],
                    shares=o["quantity"],
                ),
            )
            for f in (f for f in snap["fill"] if f["order_id"] == oid):
                command(
                    f["child_id"],
                    oms("order", oid)["version"],
                    dict(
                        kind="fill",
                        fill=dict(
                            exec_id=f["child_id"],
                            shares=f["quantity"],
                            price_cents=f["price_cents"],
                            fee_cents=f["fee_cents"],
                        ),
                    ),
                )
            if o["state"] == "CANCELED":
                command(
                    "cancel-" + oid, oms("order", oid)["version"], dict(kind="cancel")
                )
        book = oms("replay")
        require(book == oms("state"), "SIBLING_OMS_DIVERGENCE")
        positions = book["positions"]
        require(
            {s: p["shares"] for s, p in positions.items()}
            == snap["account"]["positions"]
            and sum(p["cash_cents"] for p in positions.values()) + INITIAL_CASH
            == snap["account"]["cash_cents"],
            "SIBLING_LEDGER_DIVERGENCE",
        )
    native = json.loads(
        worker(
            "transaction-cost-analysis-engine",
            [".venv/bin/python", HOME / "scripts/arrival_cost.py"],
            stdin=snap,
        )
    )
    for oid, cost in native.items():
        require(cost == desk.tca(oid)["cost_x2_cents"], "SIBLING_TCA_DIVERGENCE")
    return {
        "rust_oms": "matched",
        "tca": "matched",
        "orders": len(native),
        "positions": positions,
    }
