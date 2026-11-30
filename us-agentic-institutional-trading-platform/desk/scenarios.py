from pathlib import Path
from tempfile import TemporaryDirectory
from .adapters import execute, ITCH
from .common import require
from .service import Desk


def replay_demo(directory):
    # The native file has ITCH message order but no transport-level sequence header.
    # Number the derived, two-sided top updates in a separate simulated feed session.
    with TemporaryDirectory() as tmp:
        book = execute(ITCH, Path(tmp))
        desk = Desk(Path(tmp) / "session")
        updates = [
            r for r in book["updates"] if r[5] == "ALFA" and "-" not in (r[6], r[8])
        ]
        rows = []

        def quote(seq, row, checkpoint=False):
            return desk.command(
                "operator",
                "market",
                dict(
                    symbol=row[5],
                    sequence=seq,
                    bid_cents=int(row[6]) // 100,
                    ask_cents=int(row[8]) // 100,
                    depth={"EAST": int(row[9]), "WEST": 0},
                    checkpoint=checkpoint,
                ),
                f"replay-{seq}",
            )

        proposal = desk.command(
            "proposer",
            "propose",
            {
                "orders": [
                    dict(
                        symbol="ALFA",
                        side="buy",
                        quantity=2,
                        limit_cents=int(updates[0][8]) // 100,
                        algorithm="TWAP",
                    )
                ]
            },
            "book-proposal",
        )
        desk.command(
            "approver",
            "approve",
            dict(proposal_id=proposal["id"], proposal_hash=proposal["proposal_hash"]),
            "book-review",
        )
        seq = 1
        for i, r in enumerate(updates):
            seq += 2 if i == 1 else 1
            q = quote(seq, r)
            rows.append(
                dict(
                    source_sequence=int(r[1]),
                    feed_sequence=q["sequence"],
                    valid=q["valid"],
                    spread_cents=q["ask_cents"] - q["bid_cents"],
                    bid_size=int(r[7]),
                    ask_size=int(r[9]),
                    imbalance=(int(r[7]) - int(r[9])) / (int(r[7]) + int(r[9])),
                )
            )
        result = desk.command(
            "operator",
            "submit",
            dict(approval_id=proposal["id"], proposal_hash=proposal["proposal_hash"]),
            "gap-submit",
        )
        require(
            "STALE_QUOTE" in result["orders"][0]["decision"]["reason_codes"],
            "GAP_NOT_DETECTED",
        )
        restored = quote(seq + 1, updates[-1], True)
        require(restored["valid"] and not desk.snapshot()["child"], "INVALID_RECOVERY")
        return {
            "mode": "simulation",
            "source": "synthetic ITCH 5.0",
            "checkpoint": book["checkpoint"],
            "updates": rows,
            "gap_reject": result["orders"][0]["decision"]["reason_codes"],
            "venue_submits": 0,
            "recovered": True,
        }


def resilience_demo(directory):
    with TemporaryDirectory() as tmp:
        desk = Desk(Path(tmp))

        def review(name, qty):
            p = desk.command(
                "proposer",
                "propose",
                {
                    "orders": [
                        dict(
                            symbol="ALFA",
                            side="buy",
                            quantity=qty,
                            limit_cents=10003,
                            algorithm="TWAP",
                        )
                    ]
                },
                name,
            )
            desk.command(
                "approver",
                "approve",
                dict(proposal_id=p["id"], proposal_hash=p["proposal_hash"]),
                name,
            )
            return desk.command(
                "operator",
                "submit",
                dict(approval_id=p["id"], proposal_hash=p["proposal_hash"]),
                name,
            )["orders"][0]

        rejected = review("reject", 501)
        require(
            rejected["state"] == "RISK_REJECTED" and not desk.snapshot()["child"],
            "RISK_BYPASS",
        )
        o = review("uncertain", 15)
        args = {"order_id": o["id"]}
        desk.command("operator", "prepare", args, "prepare")
        lost = desk.command(
            "operator", "deliver", dict(args, fault="disconnect"), "timeout"
        )
        before = desk.reconcile()
        desk = Desk(Path(tmp))
        desk.command("operator", "switch", {"enabled": True}, "halt")
        desk.command("operator", "recover", args, "recover")
        desk.command("operator", "recover", args, "duplicate")
        final = desk.command("operator", "confirm_cancel", args, "cancel")
        after = desk.reconcile()
        require(
            lost["state"] == "UNKNOWN"
            and before["status"] == "hold"
            and after["status"] == "matched"
            and final["filled"] == 5
            and after["venue_fills"] == 1,
            "RECOVERY_FAILED",
        )
        return {
            "reject": rejected["decision"],
            "after_disconnect": before,
            "after_restart": after,
            "final_state": final["state"],
            "confirmed_filled": final["filled"],
            "unique_postings": after["ledger_fills"],
        }


def assets_demo(directory):
    with TemporaryDirectory() as tmp:
        path = Path(tmp)
        options = execute("options-strategy-engine", path)
        crypto = execute("crypto-market-making-simulator", path)
        prediction = execute("prediction-market-analytics", path)
        etf = execute("etf-arbitrage-simulator", path)
        return {
            "mode": "simulation",
            "option_spread": options,
            "etf": {k: v for k, v in etf.items() if k != "directory"},
            "prediction_calibration": prediction["evaluation"],
            "digital_assets": crypto["sessions"],
        }
