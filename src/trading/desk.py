from datetime import datetime, timedelta

from .domain import (
    POLICY,
    Approval,
    ExecutionEvent,
    RiskDecision,
    TradeProposal,
    digest,
)
from .paper import apply_fills, match, observed, receipt
from .policy import build, evaluate, intent
from .research import snapshot, ticker
from .store import Store, record
from .tools import QUOTE, Refusal, Registry, ReplayServer


class Desk:
    def __init__(self, path, server=None, clock=None):
        self.server = server or ReplayServer()
        self.reads = Registry(self.server)
        self.store = Store(
            path, datetime.fromisoformat(self.server.tape["clock"]), clock
        )

    def evidence(self, db, symbol, now):
        return apply_fills(
            db, snapshot(self.reads, symbol, now, self.server.tape["source"])
        )

    def research(self, request):
        conv = request.conversation
        with self.store.action(conv, "research", request.model_dump(mode="json")) as (
            db,
            now,
        ):
            symbol = ticker(request)
            facts = self.evidence(db, symbol, now)
            result = {
                "version": 1,
                "symbol": symbol,
                "citations": [
                    {"id": digest(e), **e.model_dump(mode="json")} for e in facts
                ],
            }
            record(db, conv, now, "research", result)
            return result

    def propose(self, request):
        conv = request.conversation
        with self.store.action(conv, "propose", request.model_dump(mode="json")) as (
            db,
            now,
        ):
            row = db.execute(
                "SELECT * FROM proposals WHERE conversation=? AND request_id=?",
                (conv, request.request_id),
            ).fetchone()
            if row:
                if row["request"] != request.text:
                    raise Refusal("request_id_conflict")
                return self.review(row)
            terms = intent(request.text)
            facts = self.evidence(db, terms["symbol"], now)
            proposal = build(request, terms, facts, now)
            decision = evaluate(proposal, facts, now)
            key = digest(proposal)
            db.execute(
                "INSERT INTO proposals VALUES (?,?,?,?,?,?,NULL)",
                (
                    key,
                    conv,
                    request.request_id,
                    request.text,
                    proposal.model_dump_json(),
                    decision.model_dump_json(),
                ),
            )
            result = {
                "version": 1,
                "proposal_hash": key,
                "proposal": proposal.model_dump(mode="json"),
                "risk": decision.model_dump(mode="json"),
            }
            record(
                db,
                conv,
                now,
                "evidence",
                {
                    "citations": [
                        {"id": digest(e), **e.model_dump(mode="json")} for e in facts
                    ],
                    "seed": self.server.tape["seed"],
                    "entitlement": self.server.tape["entitlement"],
                    "policy": POLICY.model_dump(mode="json"),
                },
            )
            record(db, conv, now, "proposal", result)
            return result

    @staticmethod
    def review(row):
        proposal = TradeProposal.model_validate_json(row["body"])
        if digest(proposal) != row["hash"]:
            raise Refusal("proposal_modified")
        return {
            "version": 1,
            "proposal_hash": row["hash"],
            "proposal": proposal.model_dump(mode="json"),
            "risk": RiskDecision.model_validate_json(row["decision"]).model_dump(
                mode="json"
            ),
        }

    def lookup(self, db, conv, key):
        row = db.execute(
            "SELECT * FROM proposals WHERE conversation=? AND hash=?", (conv, key)
        ).fetchone()
        if not row:
            raise Refusal("unknown_proposal")
        self.review(row)
        return row

    def check(self, db, row, now):
        proposal = TradeProposal.model_validate_json(row["body"])
        historical = RiskDecision.model_validate_json(row["decision"])
        if not historical.allowed:
            raise Refusal(",".join(historical.reasons))
        facts = self.evidence(db, proposal.symbol, now)
        decision = evaluate(proposal, facts, now)
        if not decision.allowed:
            raise Refusal(",".join(decision.reasons))
        return proposal, facts

    def approve(self, conv, key):
        with self.store.action(conv, "approve", {"proposal_hash": key}) as (db, now):
            row = self.lookup(db, conv, key)
            proposal, _ = self.check(db, row, now)
            approval = Approval(
                proposal_hash=key,
                expiry=min(
                    proposal.expiry, now + timedelta(seconds=POLICY.approval_seconds)
                ),
            )
            db.execute(
                "UPDATE proposals SET approval=? WHERE hash=?",
                (approval.model_dump_json(), key),
            )
            record(db, conv, now, "approved", approval.model_dump(mode="json"))
            return approval

    def submit(self, conv, key, *, lose_ack=False):
        with self.store.action(conv, "submit", {"proposal_hash": key}) as (db, now):
            row = self.lookup(db, conv, key)
            existing = receipt(db, key)
            if existing:
                return observed(existing)
            if not self.enabled(db):
                raise Refusal("execution_disabled")
            if row["approval"] is None:
                raise Refusal("approval_required")
            approval = Approval.model_validate_json(row["approval"])
            if approval.proposal_hash != key:
                raise Refusal("approval_mismatch")
            if now >= approval.expiry:
                raise Refusal("approval_expired")
            proposal, facts = self.check(db, row, now)
            record(
                db,
                conv,
                now,
                "pretrade_check",
                {
                    "proposal_hash": key,
                    "risk": evaluate(proposal, facts, now).model_dump(mode="json"),
                    "evidence": [e.model_dump(mode="json") for e in facts],
                },
            )
            quote = next(e.data for e in facts if e.tool == QUOTE)
            event = match(db, key, proposal, quote, lose_ack)
            record(db, conv, now, "submission", event.model_dump(mode="json"))
            return event

    def reconcile(self, conv, key):
        with self.store.action(conv, "reconcile", {"proposal_hash": key}) as (db, now):
            self.lookup(db, conv, key)
            row = receipt(db, key)
            if not row:
                raise Refusal("order_not_found")
            event = ExecutionEvent.model_validate_json(row["receipt"])
            db.execute("UPDATE orders SET acknowledged=1 WHERE id=?", (key,))
            record(db, conv, now, "reconciled", event.model_dump(mode="json"))
            return event

    @staticmethod
    def enabled(db):
        return (
            db.execute("SELECT value FROM meta WHERE key='enabled'").fetchone()[0]
            == "1"
        )

    def switch(self, enabled):
        with self.store.action("_operator", "switch") as (db, now):
            db.execute(
                "UPDATE meta SET value=? WHERE key='enabled'", (str(int(enabled)),)
            )
            result = {"version": 1, "execution_enabled": enabled}
            record(db, "_operator", now, "switch", result)
            return result
