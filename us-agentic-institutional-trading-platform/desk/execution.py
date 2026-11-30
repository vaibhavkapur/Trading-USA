import json
from pathlib import Path
from tempfile import TemporaryDirectory
from .common import ACCOUNT, HOME, require, worker
from .adapters import RISK, SOR
from .calendar import open_at

ACTIVE = {
    "RESERVED",
    "ACKNOWLEDGED",
    "DISPATCH_PENDING",
    "UNKNOWN",
    "PARTIALLY_FILLED",
    "CANCEL_PENDING",
}


def as_intent(order):
    return {
        k: order[k]
        for k in ("id", "account", "symbol", "side", "quantity", "limit_cents")
    }


def evaluate(order, orders, quotes, account, session):
    policy, now = session["policy"], session["now_ms"]
    working = [o for o in orders if o["state"] in ACTIVE and o["id"] != order["id"]]
    reservations = {
        o["id"]: {"order": as_intent(o), "remaining": o["quantity"] - o["filled"]}
        for o in working
    }
    by_symbol = {q["symbol"]: q for q in quotes}
    snap = {
        "accounts": {ACCOUNT: {"as_of_ms": now, "positions": account["positions"]}},
        "quotes": {
            q["symbol"]: {
                "mark_cents": (q["bid_cents"] + q["ask_cents"]) // 2,
                "as_of_ms": q["at_ms"],
            }
            for q in quotes
            if q["valid"]
        },
    }
    ledger = dict(
        policy=policy,
        snapshot=snap,
        reservations=reservations,
        switches={"global": session["kill"], "accounts": []},
        inconsistent=session["hold"] or any(o["state"] == "UNKNOWN" for o in working),
        last_ms=now,
    )
    intent = dict(as_intent(order), quantity=order["quantity"] - order["filled"])
    attempts = sum(
        1
        for o in orders
        if o["id"] != order["id"]
        and now - policy["rate_window_ms"] < o["created_ms"] <= now
    )
    decision = json.loads(
        worker(
            RISK,
            ["target/release/risk-snapshot"],
            stdin=dict(
                schema_version=1,
                ledger=ledger,
                order=intent,
                now_ms=now,
                attempts=attempts,
            ),
        )
    )
    reasons = decision["reason_codes"]
    if not open_at(now):
        reasons.append("SESSION_CLOSED")
    if (
        order.get("policy_version", order.get("decision", {}).get("policy_version"))
        != policy["version"]
    ):
        reasons.append("POLICY_CHANGED")
    q = by_symbol[order["symbol"]]
    if not q["valid"] or not 0 <= now - q["at_ms"] <= policy["max_age_ms"]:
        reasons.append("STALE_QUOTE")
    if now >= order["expires_ms"]:
        reasons.append("APPROVAL_EXPIRED")
    if order["side"] == "buy":
        buys = [o for o in working if o["side"] == "buy"]
        # The most expensive configured venue charges two cents/share.
        reserved = sum(
            (o["quantity"] - o["filled"]) * (o["limit_cents"] + 2) for o in buys
        )
        if (
            reserved + intent["quantity"] * (intent["limit_cents"] + 2)
            > account["cash_cents"]
        ):
            reasons.append("INSUFFICIENT_CASH")
    else:
        selling = sum(
            o["quantity"] - o["filled"]
            for o in working
            if o["symbol"] == order["symbol"] and o["side"] == "sell"
        )
        if selling + intent["quantity"] > account["positions"].get(order["symbol"], 0):
            reasons.append("INSUFFICIENT_POSITION")
    decision.update(
        allowed=not reasons,
        quote_sequence=q["sequence"],
        reservation_id=None if reasons else order["id"],
    )
    return decision


def schedule(algo, quantity):
    return json.loads(
        worker(
            "execution-management-system",
            ["build/ems_plan", algo, str(quantity), "400"],
        )
    )


def route(order, quote, count):
    # Work in the SOR's native 1/10000 USD. Consume only its first allocation decision.
    # Its independent full replay is exposed in the component workspace.
    text = [
        "SOR_SCENARIO 1",
        "meta slice 42 1736173800000 synthetic",
        f"parent {order['symbol']} {order['side']} {count} {order['limit_cents'] * 100} 30",
    ]
    for venue, depth in quote["depth"].items():
        text.append(
            f"quote 0 {venue} {quote['bid_cents'] * 100} {depth} {quote['ask_cents'] * 100} {depth}"
        )
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "slice.sor"
        path.write_text("\n".join(text) + "\n")
        raw = worker(
            SOR, ["target/release/sor", HOME / "config/venues.sor", path, "cost"]
        )
    events = [json.loads(line) for line in raw.splitlines()]
    first = events[0]["utc_ms"]
    candidates = [
        e for e in events if e["event"] == "decision" and e["utc_ms"] == first
    ]
    chosen = next((e for e in candidates if e["quantity"] > 0), None)
    require(chosen is not None, "VENUE_UNAVAILABLE")
    fees = {
        e["venue"]: e["fee_per_share"] // 100
        for e in events
        if e["event"] == "venue_policy"
    }
    return {
        "venue": chosen["venue"],
        "quantity": chosen["quantity"],
        "price_cents": chosen["touch"] // 100,
        "fee_per_share": fees[chosen["venue"]],
        "candidates": candidates,
        "quote_sequence": quote["sequence"],
    }
