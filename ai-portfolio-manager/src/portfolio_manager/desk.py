"""SQLite is the local paper adapter. A transaction covers approval, fills and audit."""

import json
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from .domain import PortfolioSnapshot, Rejected, canonical, digest, require, utc
from .optimizer import allocate, estimate
from .rebalance import RebalanceProposal, monitor, orders_for, project


@dataclass(frozen=True)
class Approval:
    proposal_hash: str
    reviewer: str
    approved_at: str
    schema_version: int = 1


def now_utc():
    return datetime.now(UTC).isoformat()


def build(policy, market, snap, method, issued_at):
    target = allocate(estimate(market, policy), policy, snap, method)
    drift = monitor(snap, target, policy)
    orders = orders_for(snap, target, policy)
    projection = project(snap, orders, policy)
    expiry = utc(issued_at) + timedelta(seconds=policy.approval_ttl_seconds)
    return RebalanceProposal(
        issued_at,
        expiry.isoformat(),
        market.source_hash,
        digest(policy),
        digest(snap),
        target,
        drift,
        orders,
        projection,
    )


def log(db, event, when, proposal_hash, details):
    db.execute(
        "INSERT INTO events(body) VALUES (?)",
        (
            canonical(
                {
                    "schema_version": 1,
                    "event": event,
                    "at": when,
                    "proposal_hash": proposal_hash,
                    **details,
                }
            ),
        ),
    )


class PaperDesk:
    def __init__(self, path, policy, market):
        self.path = path
        self.policy = policy
        self.market = market
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS account (
                    id INTEGER PRIMARY KEY CHECK (id=1), source TEXT NOT NULL, state TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS proposals (
                    hash TEXT PRIMARY KEY, body TEXT NOT NULL, receipt TEXT);
                CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, body TEXT NOT NULL);
            """)
            db.execute(
                "INSERT OR IGNORE INTO account VALUES (1,?,?)",
                (market.source_hash, canonical(market.snapshot)),
            )
            db.commit()

    @contextmanager
    def transaction(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    def account(self, db):
        source, raw = db.execute(
            "SELECT source,state FROM account WHERE id=1"
        ).fetchone()
        require(
            source == self.market.source_hash,
            "fixture changed; start a new replay ledger",
        )
        state = json.loads(raw)
        require(state["schema_version"] == 1, "unknown account schema")
        return PortfolioSnapshot.parse(state, self.policy)

    def propose(self, method, issued_at=None):
        with self.transaction() as db:
            snap = self.account(db)
            proposal = build(
                self.policy, self.market, snap, method, issued_at or now_utc()
            )
            inserted = db.execute(
                "INSERT OR IGNORE INTO proposals(hash,body) VALUES (?,?)",
                (proposal.proposal_hash, canonical(proposal)),
            ).rowcount
            if inserted:
                log(
                    db,
                    "proposal_created",
                    proposal.issued_at,
                    proposal.proposal_hash,
                    {
                        "method": method,
                        "drift": proposal.drift,
                        "order_count": len(proposal.orders),
                    },
                )
            return snap, proposal

    def execute(self, approval: Approval, clock=now_utc):
        try:
            with self.transaction() as db:
                at = clock()
                key = approval.proposal_hash
                require(
                    approval.schema_version == 1 and bool(approval.reviewer.strip()),
                    "named reviewer required",
                )
                row = db.execute(
                    "SELECT body,receipt FROM proposals WHERE hash=?", (key,)
                ).fetchone()
                require(row is not None, "unknown proposal hash")
                if row[1]:
                    return json.loads(row[1])
                stored = json.loads(row[0])
                require(
                    digest(stored) == key and stored["schema_version"] == 1,
                    "proposal integrity check failed",
                )
                require(
                    utc(stored["issued_at"])
                    <= utc(approval.approved_at)
                    <= utc(at)
                    < utc(stored["expires_at"]),
                    "expired or misdated approval",
                )
                snap = self.account(db)
                require(
                    digest(snap) == stored["snapshot_hash"]
                    and digest(self.policy) == stored["policy_hash"],
                    "portfolio or policy changed; review a fresh proposal",
                )
                proposal = build(
                    self.policy,
                    self.market,
                    snap,
                    stored["target"]["method"],
                    stored["issued_at"],
                )
                require(
                    proposal.proposal_hash == key,
                    "risk gate could not reproduce approved basket",
                )
                require(
                    proposal.drift.triggered and bool(proposal.orders),
                    "no executable rebalance",
                )
                after = proposal.projection.snapshot
                receipt = {
                    "schema_version": 1,
                    "status": "filled",
                    "approval": approval,
                    "executed_at": at,
                    "fills": proposal.orders,
                    "post_trade": after,
                    "total_fees": proposal.projection.total_fees,
                    "drift_after": monitor(after, proposal.target, self.policy),
                }
                log(db, "human_approved", at, key, {"approval": approval})
                log(
                    db,
                    "risk_gate_passed",
                    at,
                    key,
                    {"turnover": proposal.projection.turnover},
                )
                db.execute("UPDATE account SET state=? WHERE id=1", (canonical(after),))
                result = canonical(receipt)
                db.execute("UPDATE proposals SET receipt=? WHERE hash=?", (result, key))
                log(
                    db,
                    "paper_filled",
                    at,
                    key,
                    {
                        "fills": proposal.orders,
                        "nav": after.nav,
                        "fees": proposal.projection.total_fees,
                    },
                )
                log(db, "drift_measured", at, key, {"drift": receipt["drift_after"]})
                return json.loads(result)
        except Rejected as exc:
            with self.transaction() as db:
                log(
                    db,
                    "execution_rejected",
                    clock(),
                    approval.proposal_hash,
                    {"reason": str(exc)},
                )
            raise

    def trace(self):
        return read_trace(self.path)


def read_trace(path: Path):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        return [
            json.loads(raw)
            for (raw,) in db.execute("SELECT body FROM events ORDER BY id")
        ]
