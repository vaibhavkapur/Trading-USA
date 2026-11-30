"""Single-account offline command boundary. Only the matching engine can post venue fills."""

import json
import re
import sqlite3
from contextlib import closing
from decimal import Decimal
from .common import ACCOUNT, INITIAL_CASH, DeskError, canonical, digest, require
from .execution import ACTIVE, evaluate, route, schedule
from .store import Store, all_of, event, get, replay

PERMISSIONS = {
    "propose": {"proposer"},
    "approve": {"approver"},
    "submit": {"operator"},
    "prepare": {"operator"},
    "deliver": {"operator"},
    "recover": {"operator"},
    "correct": {"operator"},
    "cancel": {"operator"},
    "confirm_cancel": {"operator"},
    "switch": {"operator"},
    "market": {"operator"},
    "advance": {"operator"},
    "policy": {"operator"},
    "research": {"researcher", "proposer"},
}


def reconciliation(db, venue):
    account = get(db, "account", ACCOUNT)
    receipts = {
        r["id"]: r
        for (raw,) in venue.execute("SELECT report FROM receipts")
        if (r := json.loads(raw))["type"] == "fill"
    }
    postings = {r["id"]: r for r in all_of(db, "fill")}
    breaks = sorted(
        k
        for k in receipts.keys() | postings.keys()
        if receipts.get(k) != postings.get(k)
    )
    cash, fees, positions = INITIAL_CASH, 0, {}
    for f in receipts.values():
        signed = f["quantity"] * (1 if f["side"] == "buy" else -1)
        cash -= signed * f["price_cents"] + f["fee_cents"]
        fees += f["fee_cents"]
        positions[f["symbol"]] = positions.get(f["symbol"], 0) + signed
    if (cash, fees, positions) != (
        account["cash_cents"],
        account["fees_cents"],
        account["positions"],
    ):
        breaks.append("ACCOUNT_BALANCES")
    return {
        "status": "hold" if breaks else "matched",
        "breaks": breaks,
        "venue_fills": len(receipts),
        "ledger_fills": len(postings),
    }


class Desk(Store):
    def command(self, role, action, body, key):
        require(role in PERMISSIONS.get(action, ()), "FORBIDDEN")
        require(
            isinstance(key, str) and re.fullmatch(r"[a-zA-Z0-9._-]{1,96}", key),
            "IDEMPOTENCY_KEY_REQUIRED",
        )
        require(isinstance(body, dict), "INVALID_REQUEST")
        signature = digest([action, body])
        with self.tx() as db:
            prior = db.execute(
                "SELECT signature,response FROM commands WHERE actor=? AND key=?",
                (role, key),
            ).fetchone()
            if prior:
                require(signature == prior[0], "IDEMPOTENCY_CONFLICT")
                return json.loads(prior[1])
            ctx = Command(self, db, role, action, key)
            try:
                result = getattr(ctx, action)(**body)
            except TypeError as exc:
                raise DeskError("INVALID_REQUEST") from exc
            db.execute(
                "INSERT INTO commands VALUES(?,?,?,?)",
                (role, key, signature, canonical(result)),
            )
            return result

    def snapshot(self):
        with self.tx(False) as db:
            return {
                "schema_version": 1,
                "mode": "simulation",
                "session": get(db, "session", "clock"),
                "account": get(db, "account", ACCOUNT),
                **{
                    k: all_of(db, k)
                    for k in (
                        "quote",
                        "proposal",
                        "approval",
                        "order",
                        "fill",
                        "child",
                        "run",
                        "ticket",
                    )
                },
            }

    def audit(self, correlation=None):
        with self.tx(False) as db:
            events = [
                dict(json.loads(row[0]), hash=row[1])
                for row in db.execute("SELECT body,hash FROM journal ORDER BY seq")
            ]
            return [
                e
                for e in events
                if correlation is None or e["correlation_id"] == correlation
            ]

    def reconcile(self):
        with self.tx(False) as db, closing(sqlite3.connect(self.venue_path)) as venue:
            return dict(reconciliation(db, venue), journal=replay(db))

    def tca(self, order_id):
        with self.tx(False) as db:
            order = get(db, "order", order_id)
            fills = [f for f in all_of(db, "fill") if f["order_id"] == order_id]
            q = get(db, "quote", order["symbol"])
            now = get(db, "session", "clock")
            fresh = (
                q["valid"] and now["now_ms"] - q["at_ms"] <= now["policy"]["max_age_ms"]
            )
            unfilled = order["quantity"] - order["filled"]
            sign = 1 if order["side"] == "buy" else -1
            notional = sum(f["price_cents"] * f["quantity"] for f in fills)
            fees = sum(f["fee_cents"] for f in fills)
            mid = order["arrival_mid_x2"]
            cost2 = (
                sign * (2 * notional - mid * order["filled"]) + 2 * fees
                if mid is not None
                else None
            )
            return {
                "parent_id": order_id,
                "benchmark": "arrival midpoint",
                "benchmark_at_ms": order["benchmark_at_ms"],
                "arrival_mid_x2_cents": mid,
                "filled": order["filled"],
                "unfilled": unfilled,
                "fees_cents": fees,
                "fill_notional_cents": notional,
                "cost_x2_cents": cost2,
                "vwap_cents": str(Decimal(notional) / order["filled"])
                if fills
                else None,
                "opportunity_x2_cents": sign
                * unfilled
                * (q["ask_cents"] + q["bid_cents"] - mid)
                if fresh and mid is not None
                else None,
                "quality": "fresh" if fresh and mid is not None else "missing_or_stale",
            }


class Command:
    def __init__(self, desk, db, actor, action, key):
        self.desk, self.db, self.actor = desk, db, actor
        self.session = get(db, "session", "clock")
        self.now = self.session["now_ms"]
        self.token = digest([actor, action, key])[:24]
        self.cid = self.token

    def save(self, kind, key, data, name):
        event(
            self.db,
            kind,
            key,
            data,
            name,
            self.actor,
            self.cid,
            self.now,
            cause=self.token,
        )
        return data

    def lookup_order(self, order_id):
        order = get(self.db, "order", order_id)
        self.cid = order["correlation_id"]
        return order

    def research(self, prompt):
        from .research import PROMPT, SHORT_PROMPT

        require(isinstance(prompt, str) and len(prompt) <= 500, "JOB_BUDGET_EXCEEDED")
        require(
            prompt.strip().casefold() in {PROMPT.casefold(), SHORT_PROMPT.casefold()},
            "UNSUPPORTED_REQUEST",
        )
        require(
            sum(t["status"] == "queued" for t in all_of(self.db, "ticket")) < 4,
            "JOB_QUEUE_FULL",
        )
        return self.save(
            "ticket",
            self.token,
            dict(
                id=self.token,
                prompt=prompt,
                status="queued",
                now_ms=self.now,
                account=get(self.db, "account", ACCOUNT),
                quotes=all_of(self.db, "quote"),
            ),
            "research.queued",
        )

    def propose(
        self,
        orders,
        mode="simulation",
        account=ACCOUNT,
        run_id=None,
        ttl_ms=90000,
        replaces=None,
    ):
        require(mode == "simulation", "MODE_MISMATCH")
        require(account == ACCOUNT, "ACCOUNT_SCOPE")
        require(type(ttl_ms) is int and 0 < ttl_ms <= 300000, "INVALID_EXPIRY")
        require(isinstance(orders, list) and 1 <= len(orders) <= 8, "INVALID_BATCH")
        if run_id is not None:
            run = get(self.db, "run", run_id)
            require(orders == run["orders"], "RESEARCH_ORDER_MISMATCH")
            tickets = [
                t for t in all_of(self.db, "ticket") if t.get("run_id") == run_id
            ]
            require(tickets, "RESEARCH_TICKET_MISSING")
            self.cid = tickets[-1]["id"]
        for item in orders:
            require(
                isinstance(item, dict)
                and set(item)
                == {"symbol", "side", "quantity", "limit_cents", "algorithm"},
                "INVALID_ORDER",
            )
            get(self.db, "quote", item["symbol"])
            require(
                item["side"] in ("buy", "sell")
                and item["algorithm"] in ("TWAP", "VWAP", "POV"),
                "INVALID_ORDER",
            )
            require(
                all(
                    type(item[k]) is int and 0 < item[k] <= 100000000
                    for k in ("quantity", "limit_cents")
                ),
                "INVALID_ORDER",
            )
        if replaces is not None:
            predecessor = get(self.db, "order", replaces)
            require(
                len(orders) == 1
                and predecessor["state"] == "CANCELED"
                and orders[0]["symbol"] == predecessor["symbol"]
                and orders[0]["side"] == predecessor["side"]
                and orders[0]["quantity"]
                <= predecessor["quantity"] - predecessor["filled"],
                "INVALID_REPLACEMENT",
            )
        p = dict(
            id=self.token,
            schema_version=1,
            account=account,
            mode=mode,
            orders=orders,
            run_id=run_id,
            replaces=replaces,
            evidence_ids=[run_id] if run_id else [],
            created_ms=self.now,
            expires_ms=self.now + ttl_ms,
            policy_version=self.session["policy"]["version"],
            correlation_id=self.cid,
        )
        return self.save(
            "proposal", p["id"], dict(p, proposal_hash=digest(p)), "proposal.created"
        )

    def approve(self, proposal_id, proposal_hash):
        p = get(self.db, "proposal", proposal_id)
        self.cid = p["correlation_id"]
        require(p["proposal_hash"] == proposal_hash, "PROPOSAL_HASH_MISMATCH")
        require(self.now < p["expires_ms"], "APPROVAL_EXPIRED")
        require(
            not self.db.execute(
                "SELECT 1 FROM objects WHERE kind='approval' AND id=?", (proposal_id,)
            ).fetchone(),
            "ALREADY_APPROVED",
        )
        require(
            p["policy_version"] == self.session["policy"]["version"], "POLICY_CHANGED"
        )
        for item in p["orders"]:
            q = get(self.db, "quote", item["symbol"])
            require(
                q["valid"]
                and 0 <= self.now - q["at_ms"] <= self.session["policy"]["max_age_ms"],
                "STALE_QUOTE",
            )
        return self.save(
            "approval",
            proposal_id,
            dict(
                id=proposal_id,
                actor=self.actor,
                proposal_hash=proposal_hash,
                approved_ms=self.now,
                expires_ms=p["expires_ms"],
                account=ACCOUNT,
                mode="simulation",
                used=False,
            ),
            "approval.granted",
        )

    def decision(self, o):
        verdict = evaluate(
            o,
            all_of(self.db, "order"),
            all_of(self.db, "quote"),
            get(self.db, "account", ACCOUNT),
            self.session,
        )
        # A committed venue receipt can precede the ledger commit. Hold every other
        # dispatch until recovery has applied that receipt, including after a restart.
        with closing(sqlite3.connect(self.desk.venue_path)) as venue:
            if reconciliation(self.db, venue)["breaks"]:
                verdict["reason_codes"].append("RECONCILIATION_HOLD")
                verdict.update(allowed=False, reservation_id=None)
        return verdict

    def submit(self, approval_id, proposal_hash, mode="simulation"):
        require(mode == "simulation", "MODE_MISMATCH")
        a = get(self.db, "approval", approval_id)
        p = get(self.db, "proposal", approval_id)
        self.cid = p["correlation_id"]
        require(not a["used"], "APPROVAL_CONSUMED")
        require(self.now < a["expires_ms"], "APPROVAL_EXPIRED")
        require(
            proposal_hash == a["proposal_hash"] == p["proposal_hash"]
            and digest({k: v for k, v in p.items() if k != "proposal_hash"})
            == proposal_hash,
            "PROPOSAL_HASH_MISMATCH",
        )
        require(
            p["policy_version"] == self.session["policy"]["version"], "POLICY_CHANGED"
        )
        replaces = p.get("replaces")
        if replaces:
            require(
                not any(
                    o.get("replaces") == replaces and o["state"] != "RISK_REJECTED"
                    for o in all_of(self.db, "order")
                ),
                "ALREADY_REPLACED",
            )
        self.save("approval", approval_id, dict(a, used=True), "approval.consumed")
        batch = []
        for i, item in enumerate(p["orders"]):
            q = get(self.db, "quote", item["symbol"])
            o = dict(
                item,
                id=f"{approval_id}-{i + 1}",
                account=ACCOUNT,
                approval_id=approval_id,
                replaces=replaces,
                created_ms=self.now,
                expires_ms=a["expires_ms"],
                policy_version=p["policy_version"],
                correlation_id=self.cid,
                filled=0,
                child=None,
                cancel_requested=False,
                arrival_mid_x2=q["bid_cents"] + q["ask_cents"]
                if q["valid"]
                and self.now - q["at_ms"] <= self.session["policy"]["max_age_ms"]
                else None,
                benchmark_at_ms=q["at_ms"],
                targets=[],
                slot=0,
                state="RISK_PENDING",
            )
            self.save("order", o["id"], o, "order.requested")
            d = self.decision(o)
            if d["allowed"]:
                o["targets"] = schedule(item["algorithm"], item["quantity"])
            o.update(state="RESERVED" if d["allowed"] else "RISK_REJECTED", decision=d)
            self.save("order", o["id"], o, "order." + o["state"].lower())
            batch.append(o)
        if any(o["state"] == "RISK_REJECTED" for o in batch):
            for o in batch:
                if o["state"] == "RESERVED":
                    o.update(state="RISK_REJECTED")
                    o["decision"].update(
                        allowed=False,
                        reason_codes=["BATCH_REJECTED"],
                        reservation_id=None,
                    )
                    self.save("order", o["id"], o, "batch.rejected")
        return {"orders": batch}

    def prepare(self, order_id):
        o = self.lookup_order(order_id)
        require(
            o["state"] in {"RESERVED", "PARTIALLY_FILLED"} and not o["child"],
            "ORDER_NOT_DISPATCHABLE",
        )
        require(not o["cancel_requested"], "CANCEL_PENDING")
        while o["slot"] < len(o["targets"]) and o["targets"][o["slot"]] <= o["filled"]:
            o["slot"] += 1
        due = o["created_ms"] + o["slot"] * 1000
        if due > self.now:
            self.advance(due - self.now)
        decision = self.decision(o)
        if not decision["allowed"]:
            o.update(state="CANCELED", decision=decision)
            return self.save("order", o["id"], o, "dispatch.blocked")
        if o["slot"] == len(o["targets"]):
            o["state"] = "CANCELED"
            return self.save("order", o["id"], o, "mandate.completed")
        q = get(self.db, "quote", o["symbol"])
        selection = route(o, q, o["targets"][o["slot"]] - o["filled"])
        child = dict(
            selection,
            id=f"{o['id']}-{o['filled']}",
            order_id=o["id"],
            state="PENDING",
            as_of_ms=self.now,
            slot=o["slot"],
        )
        self.save("child", child["id"], child, "dispatch.intent")
        o.update(child=child["id"], state="DISPATCH_PENDING")
        return self.save("order", o["id"], o, "order.dispatch_pending")

    def deliver(self, order_id, fault=None):
        require(fault in (None, "disconnect", "reject"), "INVALID_FAULT")
        o = self.lookup_order(order_id)
        require(
            o["child"] and o["state"] == "DISPATCH_PENDING", "ORDER_NOT_DISPATCHABLE"
        )
        c = get(self.db, "child", o["child"])
        q = get(self.db, "quote", o["symbol"])
        with closing(sqlite3.connect(self.desk.venue_path)) as v, v:
            # A prior process may have committed the receipt and crashed before the OMS commit.
            existing = v.execute(
                "SELECT report FROM receipts WHERE child=?", (c["id"],)
            ).fetchone()
            if existing:
                return self.apply(o, c, json.loads(existing[0]))
            decision = self.decision(o)
            price = q["ask_cents"] if o["side"] == "buy" else q["bid_cents"]
            good = (
                decision["allowed"]
                and not o["cancel_requested"]
                and q["sequence"] == c["quote_sequence"]
                and q["depth"][c["venue"]] >= c["quantity"]
                and price == c["price_cents"]
                and c["quantity"] <= o["quantity"] - o["filled"]
                and (
                    price <= o["limit_cents"]
                    if o["side"] == "buy"
                    else price >= o["limit_cents"]
                )
            )
            if not good:
                self.save(
                    "child", c["id"], dict(c, state="BLOCKED"), "dispatch.blocked"
                )
                o.update(child=None, state="CANCELED", decision=decision)
                return self.save("order", o["id"], o, "order.canceled")
            report = dict(
                id=f"{c['venue']}.{ACCOUNT}.S1.{c['id']}",
                type="reject" if fault == "reject" else "fill",
                order_id=o["id"],
                child_id=c["id"],
                symbol=o["symbol"],
                side=o["side"],
                venue=c["venue"],
                at_ms=self.now,
                quantity=c["quantity"],
                price_cents=price,
                fee_cents=c["quantity"] * c["fee_per_share"],
            )
            v.execute("INSERT INTO receipts VALUES(?,?)", (c["id"], canonical(report)))
        if fault == "disconnect":
            o["state"] = "UNKNOWN"
            return self.save("order", o["id"], o, "submit.unknown")
        return self.apply(o, c, report)

    def apply(self, o, c, r):
        require(
            r["type"] in {"fill", "reject"}
            and r["child_id"] == c["id"]
            and r["order_id"] == o["id"]
            and r["id"] == f"{c['venue']}.{ACCOUNT}.S1.{c['id']}"
            and r["symbol"] == o["symbol"]
            and r["side"] == o["side"]
            and r["venue"] == c["venue"]
            and r["price_cents"] == c["price_cents"]
            and r["quantity"] == c["quantity"]
            and r["fee_cents"] == c["fee_per_share"] * r["quantity"],
            "REPORT_MISMATCH",
        )
        if r["type"] == "fill":
            if self.db.execute(
                "SELECT 1 FROM objects WHERE kind='fill' AND id=?", (r["id"],)
            ).fetchone():
                require(get(self.db, "fill", r["id"]) == r, "CONFLICTING_REPORT")
                return o
            require(
                0 < r["quantity"] <= c["quantity"]
                and o["filled"] + r["quantity"] <= o["quantity"],
                "OVERFILL",
            )
            self.save(
                "child", c["id"], dict(c, state="ACKNOWLEDGED"), "venue.acknowledged"
            )
            self.save("fill", r["id"], r, "fill.applied")
            a = get(self.db, "account", ACCOUNT)
            signed = r["quantity"] * (1 if o["side"] == "buy" else -1)
            a["positions"][o["symbol"]] = a["positions"].get(o["symbol"], 0) + signed
            a["cash_cents"] -= signed * r["price_cents"] + r["fee_cents"]
            a["fees_cents"] += r["fee_cents"]
            self.save("account", ACCOUNT, a, "ledger.posted")
            q = get(self.db, "quote", o["symbol"])
            if q["sequence"] == c["quote_sequence"]:
                q["depth"][c["venue"]] -= r["quantity"]
                self.save("quote", o["symbol"], q, "liquidity.consumed")
            o["filled"] += r["quantity"]
            o["state"] = (
                "FILLED"
                if o["filled"] == o["quantity"]
                else "CANCEL_PENDING"
                if o["cancel_requested"]
                else "PARTIALLY_FILLED"
            )
        else:
            o["state"] = "REJECTED"
        self.save(
            "child",
            c["id"],
            dict(c, state="FILLED" if r["type"] == "fill" else "REJECTED"),
            "venue." + r["type"],
        )
        o["child"] = None
        return self.save("order", o["id"], o, "order." + o["state"].lower())

    def correct(self, order_id, fill_id, expected_hash, price_cents, fee_cents):
        """Issue a price/fee correction in the independent offline counterparty."""
        o = self.lookup_order(order_id)
        old = get(self.db, "fill", fill_id)
        require(
            old["order_id"] == order_id and digest(old) == expected_hash,
            "CORRECTION_CONFLICT",
        )
        require(
            type(price_cents) is int
            and price_cents > 0
            and type(fee_cents) is int
            and 0 <= fee_cents <= old["quantity"] * 2
            and (
                price_cents <= o["limit_cents"]
                if o["side"] == "buy"
                else price_cents >= o["limit_cents"]
            ),
            "INVALID_CORRECTION",
        )
        revised = dict(old, price_cents=price_cents, fee_cents=fee_cents)
        with closing(sqlite3.connect(self.desk.venue_path)) as venue, venue:
            prior = venue.execute(
                "SELECT previous,revised FROM corrections WHERE id=?", (self.token,)
            ).fetchone()
            if prior:
                require(
                    prior == (canonical(old), canonical(revised)), "CORRECTION_CONFLICT"
                )
            else:
                updated = venue.execute(
                    "UPDATE receipts SET report=? WHERE child=? AND report=?",
                    (canonical(revised), old["child_id"], canonical(old)),
                )
                require(updated.rowcount == 1, "CORRECTION_CONFLICT")
                venue.execute(
                    "INSERT INTO corrections VALUES(?,?,?,?)",
                    (self.token, order_id, canonical(old), canonical(revised)),
                )
        self.apply_corrections(order_id)
        return get(self.db, "fill", fill_id)

    def apply_corrections(self, order_id):
        with closing(sqlite3.connect(self.desk.venue_path)) as venue:
            rows = venue.execute(
                "SELECT id,previous,revised FROM corrections WHERE parent=? ORDER BY rowid",
                (order_id,),
            ).fetchall()
        for key, previous, revised in rows:
            if self.db.execute(
                "SELECT 1 FROM objects WHERE kind='correction' AND id=?", (key,)
            ).fetchone():
                continue
            old, new = json.loads(previous), json.loads(revised)
            require(get(self.db, "fill", old["id"]) == old, "CORRECTION_CONFLICT")
            signed = old["quantity"] * (1 if old["side"] == "buy" else -1)
            fee_change = new["fee_cents"] - old["fee_cents"]
            account = get(self.db, "account", ACCOUNT)
            account["cash_cents"] -= (
                signed * (new["price_cents"] - old["price_cents"]) + fee_change
            )
            account["fees_cents"] += fee_change
            self.save(
                "correction", key, dict(previous=old, revised=new), "venue.correction"
            )
            self.save("fill", new["id"], new, "fill.corrected")
            self.save("account", ACCOUNT, account, "ledger.adjusted")

    def recover(self, order_id):
        o = self.lookup_order(order_id)
        self.apply_corrections(order_id)
        if not o["child"]:
            return o
        c = get(self.db, "child", o["child"])
        with closing(sqlite3.connect(self.desk.venue_path)) as v:
            r = v.execute(
                "SELECT report FROM receipts WHERE child=?", (c["id"],)
            ).fetchone()
        if r:
            return self.apply(o, c, json.loads(r[0]))
        # Only this simulator can authoritatively confirm absence under the write lock.
        return o

    def cancel(self, order_id):
        o = self.lookup_order(order_id)
        require(o["state"] in ACTIVE, "ORDER_TERMINAL")
        o.update(
            cancel_requested=True,
            state="CANCEL_PENDING" if o["state"] != "UNKNOWN" else "UNKNOWN",
        )
        return self.save("order", o["id"], o, "cancel.requested")

    def confirm_cancel(self, order_id):
        o = self.recover(order_id)
        require(o["cancel_requested"], "CANCEL_NOT_REQUESTED")
        if o["state"] in {"FILLED", "REJECTED", "CANCELED"}:
            return o
        if o["child"]:
            c = get(self.db, "child", o["child"])
            self.save(
                "child", c["id"], dict(c, state="CANCELED"), "venue.cancel_confirmed"
            )
        o.update(child=None, state="CANCELED")
        return self.save("order", o["id"], o, "cancel.confirmed")

    def switch(self, enabled):
        require(type(enabled) is bool, "INVALID_SWITCH")
        self.session["kill"] = enabled
        self.save(
            "session",
            "clock",
            self.session,
            "kill.enabled" if enabled else "kill.reset",
        )
        if enabled:
            for o in all_of(self.db, "order"):
                if o["state"] in ACTIVE:
                    self.cancel(o["id"])
        return self.session

    def policy(self, expected_version, limits):
        current = self.session["policy"]
        require(expected_version == current["version"], "POLICY_VERSION_CONFLICT")
        bounds = {
            "max_quantity": 1000000,
            "max_order_cents": 100000000,
            "max_gross_cents": 100000000,
            "max_net_cents": 100000000,
            "collar_bps": 10000,
            "max_age_ms": 300000,
            "max_orders_in_window": 1000,
        }
        require(
            isinstance(limits, dict)
            and limits
            and all(
                k in bounds and type(v) is int and 0 < v <= bounds[k]
                for k, v in limits.items()
            ),
            "INVALID_POLICY",
        )
        self.session["policy"] = dict(current, **limits, version=current["version"] + 1)
        return self.save("session", "clock", self.session, "policy.revised")

    def advance(self, milliseconds):
        require(
            type(milliseconds) is int and 0 < milliseconds <= 86400000, "INVALID_CLOCK"
        )
        self.now += milliseconds
        self.session["now_ms"] = self.now
        return self.save("session", "clock", self.session, "clock.advanced")

    def market(self, symbol, sequence, bid_cents, ask_cents, depth, checkpoint=False):
        q = get(self.db, "quote", symbol)
        require(
            type(checkpoint) is bool
            and type(sequence) is int
            and sequence > q["sequence"],
            "SEQUENCE_REGRESSION",
        )
        require(
            all(type(p) is int for p in (bid_cents, ask_cents))
            and 0 < bid_cents <= ask_cents <= 10000000,
            "INVALID_QUOTE",
        )
        require(
            isinstance(depth, dict)
            and set(depth) == {"EAST", "WEST"}
            and all(type(n) is int and 0 <= n <= 100000 for n in depth.values()),
            "INVALID_DEPTH",
        )
        valid = checkpoint or (q["valid"] and sequence == q["sequence"] + 1)
        q.update(
            valid=valid,
            sequence=sequence,
            bid_cents=bid_cents,
            ask_cents=ask_cents,
            depth=depth,
            at_ms=self.now,
        )
        return self.save(
            "quote",
            symbol,
            q,
            "book.checkpoint"
            if checkpoint
            else "quote.updated"
            if valid
            else "book.gap",
        )
