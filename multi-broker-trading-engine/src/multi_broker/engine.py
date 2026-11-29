"""A single local dispatcher. Only queued commands may cross the broker boundary."""

import fcntl
import json
import logging
import sqlite3
import time
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from threading import RLock

from .config import CAPABILITIES, MARKET, ROUTING
from .domain import (
    AccountSnapshot,
    Adapter,
    BrokerUnavailable,
    EngineError,
    Fill,
    OrderIntent,
    ReconciliationDiff,
    Report,
)
from .paper import AlpacaPaper
from .simulator import FixtureBroker

SCHEMA = """
CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS opening(broker TEXT PRIMARY KEY, snapshot TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS orders(
    id TEXT PRIMARY KEY, intent TEXT NOT NULL, broker TEXT NOT NULL, state TEXT NOT NULL,
    report TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS outbox(
    seq INTEGER PRIMARY KEY, order_id TEXT REFERENCES orders, command TEXT NOT NULL, stage TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS fills(
    order_id TEXT REFERENCES orders, cumulative INTEGER, payload TEXT NOT NULL, PRIMARY KEY(order_id,cumulative));
CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY, utc TEXT NOT NULL, payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS calls(broker TEXT, at REAL);
"""
LOG = logging.getLogger(__name__)
TERMINAL = {"filled", "canceled", "rejected"}


class Engine:
    def __init__(self, directory: Path, *, paper: bool = False, clock=time.time):
        directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / "journal.sqlite"
        self.lock = RLock()
        self.clock = clock
        self.paper = paper
        self.owner = (directory / "dispatcher.sqlite.lock").open("a")
        self.adapters: dict[str, Adapter] = {}
        try:
            fcntl.flock(self.owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.transaction() as db:
                db.executescript(SCHEMA)
                self._bind(db, "schema_version", "1")
                self._bind(db, "mode", "alpaca-paper" if paper else "fixtures")
            if paper:
                adapter = AlpacaPaper.from_env()
                self.adapters["alpaca"] = adapter
                account_id, _ = adapter.account()
                with self.transaction() as db:
                    self._bind(db, "alpaca_account", account_id)
            else:
                self.adapters = {
                    b: FixtureBroker(b, directory / "brokers.sqlite")
                    for b in CAPABILITIES
                }
            for broker, adapter in self.adapters.items():
                with self.transaction() as db:
                    if not db.execute(
                        "SELECT 1 FROM opening WHERE broker=?", (broker,)
                    ).fetchone():
                        snapshot = (
                            adapter.positions()
                            if paper
                            else AccountSnapshot(
                                cash_usd=MARKET["opening_cash_usd"], positions={}
                            )
                        )
                        db.execute(
                            "INSERT INTO opening VALUES(?,?)",
                            (broker, snapshot.model_dump_json()),
                        )
        except BaseException:
            self.close()
            raise

    def close(self):
        for adapter in self.adapters.values():
            if isinstance(adapter, AlpacaPaper):
                adapter.close()
        self.owner.close()

    @contextmanager
    def transaction(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                db.execute("BEGIN IMMEDIATE")
                yield db

    @staticmethod
    def _bind(db, key, value):
        db.execute("INSERT OR IGNORE INTO metadata VALUES(?,?)", (key, value))
        if (
            db.execute("SELECT value FROM metadata WHERE key=?", (key,)).fetchone()[0]
            != value
        ):
            raise EngineError(
                "journal_mismatch", f"Journal {key} does not match this dispatcher"
            )

    def _budget(self, db, broker, *, consume=True):
        now = self.clock()
        db.execute("DELETE FROM calls WHERE at<=?", (now - 60,))
        count = db.execute(
            "SELECT COUNT(*) FROM calls WHERE broker=?", (broker,)
        ).fetchone()[0]
        if count >= CAPABILITIES[broker].calls_per_minute:
            raise EngineError(
                "rate_limit", f"{broker} adapter budget exhausted for this minute", 429
            )
        if consume:
            db.execute("INSERT INTO calls VALUES(?,?)", (broker, now))

    def _event(self, db, order_id, kind, **fields):
        utc = datetime.fromtimestamp(self.clock(), UTC).isoformat()
        payload = json.dumps(
            {"schema_version": 1, "client_order_id": order_id, "kind": kind, **fields}
        )
        db.execute("INSERT INTO events(utc,payload) VALUES(?,?)", (utc, payload))
        LOG.info("%s", payload)

    def events(self, after=0, limit=100):
        with self.transaction() as db:
            return [
                {"seq": row[0], "utc": row[1], **json.loads(row[2])}
                for row in db.execute(
                    "SELECT seq,utc,payload FROM events WHERE seq>? ORDER BY seq LIMIT ?",
                    (after, limit),
                )
            ]

    @staticmethod
    def _row(db, order_id):
        row = db.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
        if not row:
            raise EngineError("unknown_order", "Unknown client order ID", 404)
        return row

    def get(self, order_id):
        with self.transaction() as db:
            row = self._row(db, order_id)
            return {
                "schema_version": 1,
                "intent": json.loads(row["intent"]),
                "broker": row["broker"],
                "state": row["state"],
                "detail": row["detail"],
                "last_report": json.loads(row["report"]) if row["report"] else None,
                "fills": [
                    json.loads(f[0])
                    for f in db.execute(
                        "SELECT payload FROM fills WHERE order_id=? ORDER BY cumulative",
                        (order_id,),
                    )
                ],
            }

    def _select(self, intent):
        if intent.quantity > ROUTING["max_quantity"] or (
            intent.limit_price is not None
            and intent.quantity * intent.limit_price
            > Decimal(ROUTING["max_limit_value_usd"])
        ):
            raise EngineError(
                "risk_limit",
                "Order exceeds the configured quantity or limit-value cap",
                422,
            )
        if not self.paper:
            asset = MARKET["instruments"].get(intent.instrument.symbol)
            if not asset or asset["asset_class"] != intent.instrument.asset_class:
                raise EngineError(
                    "unknown_instrument",
                    "Instrument is outside the fixture universe",
                    422,
                )
        candidates = [intent.broker] if intent.broker else ROUTING["priority"]
        for broker in candidates:
            if broker in self.adapters and CAPABILITIES[broker].supports(intent):
                return broker
        raise EngineError(
            "unsupported",
            "No selected broker supports this asset, order type and session",
            422,
        )

    def _enqueue(self, db, intent, broker, command):
        order_id = intent.client_order_id
        self._budget(db, broker, consume=False)
        db.execute(
            "INSERT INTO outbox(order_id,command,stage) VALUES(?,?,'queued')",
            (order_id, command),
        )
        db.execute(
            "UPDATE orders SET state='queued',detail=NULL WHERE id=?", (order_id,)
        )
        self._event(db, order_id, "queued", broker=broker, command=command)

    def submit(self, intent: OrderIntent):
        order_id = intent.client_order_id
        with self.lock:
            with self.transaction() as db:
                row = db.execute(
                    "SELECT intent FROM orders WHERE id=?", (order_id,)
                ).fetchone()
                if row:
                    if OrderIntent.model_validate_json(row[0]) != intent:
                        raise EngineError(
                            "id_conflict",
                            "Client order ID is already bound to a different intent",
                        )
                else:
                    broker = self._select(intent)
                    db.execute(
                        "INSERT INTO orders(id,intent,broker,state) VALUES(?,?,?,'queued')",
                        (order_id, intent.model_dump_json(), broker),
                    )
                    self._enqueue(db, intent, broker, "submit")
            return self._dispatch(order_id)

    def cancel(self, order_id):
        with self.lock:
            with self.transaction() as db:
                row = self._row(db, order_id)
                if row["state"] in ("open", "partially_filled"):
                    self._enqueue(
                        db,
                        OrderIntent.model_validate_json(row["intent"]),
                        row["broker"],
                        "cancel",
                    )
                elif row["state"] not in ("canceled", "pending_cancel"):
                    raise EngineError(
                        "cannot_cancel",
                        f"Order is {row['state']}. Check its status first.",
                    )
            return self._dispatch(order_id)

    def drain(self):
        """Recover only commands for which no network call was attempted."""
        with self.lock:
            with self.transaction() as db:
                ids = [
                    r[0]
                    for r in db.execute(
                        "SELECT order_id FROM outbox WHERE stage='queued' ORDER BY seq"
                    )
                ]
            return [self._dispatch(order_id) for order_id in ids]

    def _dispatch(self, order_id):
        with self.transaction() as db:
            cmd = db.execute(
                "SELECT * FROM outbox WHERE order_id=? AND stage='queued'", (order_id,)
            ).fetchone()
            if cmd:
                row = self._row(db, order_id)
                broker = row["broker"]
                self._budget(db, broker)
                db.execute(
                    "UPDATE outbox SET stage='claimed' WHERE seq=?", (cmd["seq"],)
                )
                db.execute(
                    "UPDATE orders SET state='uncertain',detail='Dispatch claimed. Reconcile before further action.' WHERE id=?",
                    (order_id,),
                )
                self._event(
                    db,
                    order_id,
                    "dispatch_claimed",
                    command=cmd["command"],
                    broker=broker,
                )
        if cmd:
            adapter = self.adapters[broker]
            intent = OrderIntent.model_validate_json(row["intent"])
            try:
                if cmd["command"] == "submit":
                    report = adapter.submit(intent)
                else:
                    previous = Report.model_validate_json(row["report"])
                    report = adapter.cancel(intent, previous)
                self._apply(intent, report)
            except BrokerUnavailable as exc:
                with self.transaction() as db:
                    db.execute(
                        "UPDATE orders SET detail=? WHERE id=?", (str(exc), order_id)
                    )
                    self._event(
                        db, order_id, "uncertain", broker=broker, reason=str(exc)
                    )
        return self.get(order_id)

    def reconcile(self, order_id):
        with self.lock:
            with self.transaction() as db:
                row = self._row(db, order_id)
                if row["state"] == "queued":
                    raise EngineError("queued", "Command still awaits dispatch")
                self._budget(db, row["broker"])
            intent = OrderIntent.model_validate_json(row["intent"])
            try:
                report = self.adapters[row["broker"]].status(intent)
                self._apply(intent, report)
            except BrokerUnavailable as exc:
                with self.transaction() as db:
                    self._event(db, order_id, "reconciliation_failed", reason=str(exc))
                raise EngineError("reconciliation_failed", str(exc), 503) from exc
            return self.get(order_id)

    def _apply(self, intent: OrderIntent, report: Report):
        order_id = intent.client_order_id
        with self.transaction() as db:
            row = self._row(db, order_id)
            prev = Report.model_validate_json(row["report"]) if row["report"] else None
            qty, value = report.filled_quantity, report.filled_value
            delta = qty - (prev.filled_quantity if prev else 0)
            cost = value - (prev.filled_value if prev else 0)
            if report.client_order_id != order_id or row["broker"] != report.broker:
                raise BrokerUnavailable("Unexpected broker or client order ID")
            if prev and prev.broker_order_id != report.broker_order_id:
                raise BrokerUnavailable("Broker order ID changed")
            if prev and prev.state in TERMINAL and prev != report:
                raise BrokerUnavailable("Broker attempted to revise a terminal order")
            if delta < 0 or cost < 0 or (delta == 0) != (cost == 0):
                raise BrokerUnavailable("Cumulative executions regressed or disagree")
            if qty > intent.quantity or (qty == intent.quantity) != (
                report.state == "filled"
            ):
                raise BrokerUnavailable(
                    "Filled quantity disagrees with order size or status"
                )
            if (report.state in ("open", "rejected") and qty) or (
                report.state == "partially_filled" and not qty
            ):
                raise BrokerUnavailable(
                    "Execution quantity disagrees with broker status"
                )
            if delta:
                fill = Fill(
                    client_order_id=order_id,
                    cumulative_quantity=qty,
                    quantity=delta,
                    value_usd=cost,
                )
                db.execute(
                    "INSERT INTO fills VALUES(?,?,?)",
                    (order_id, qty, fill.model_dump_json()),
                )
                self._event(db, order_id, "fill", fill=fill.model_dump(mode="json"))
            if row["state"] != report.state or prev != report:
                self._event(
                    db, order_id, "broker_report", report=report.model_dump(mode="json")
                )
            db.execute(
                "UPDATE orders SET state=?,report=?,detail=? WHERE id=?",
                (report.state, report.model_dump_json(), report.reason, order_id),
            )
            db.execute(
                "UPDATE outbox SET stage='observed' WHERE order_id=? AND stage='claimed'",
                (order_id,),
            )

    def account(self, broker):
        with self.lock:
            if broker not in self.adapters:
                raise EngineError(
                    "unknown_broker", "Broker is unavailable in this mode", 404
                )
            with self.transaction() as db:
                self._budget(db, broker)
                opening = AccountSnapshot.model_validate_json(
                    db.execute(
                        "SELECT snapshot FROM opening WHERE broker=?", (broker,)
                    ).fetchone()[0]
                )
                cash, positions = opening.cash_usd, opening.positions.copy()
                for row in db.execute(
                    "SELECT intent,payload FROM orders JOIN fills ON orders.id=fills.order_id WHERE broker=?",
                    (broker,),
                ):
                    intent = OrderIntent.model_validate_json(row[0])
                    fill = Fill.model_validate_json(row[1])
                    sign = 1 if intent.side == "buy" else -1
                    symbol = intent.instrument.symbol
                    positions[symbol] = positions.get(symbol, 0) + sign * fill.quantity
                    cash -= sign * fill.value_usd
            local = AccountSnapshot(
                cash_usd=cash, positions={s: q for s, q in positions.items() if q}
            )
            try:
                remote = self.adapters[broker].positions()
            except BrokerUnavailable as exc:
                raise EngineError("account_unavailable", str(exc), 503) from exc
            diffs = {
                s: remote.positions.get(s, 0) - local.positions.get(s, 0)
                for s in local.positions.keys() | remote.positions.keys()
            }
            diff = ReconciliationDiff(
                broker=broker,
                cash_difference_usd=remote.cash_usd - cash,
                position_differences={s: q for s, q in diffs.items() if q},
            )
            return {
                "schema_version": 1,
                "projected": local,
                "observed": remote,
                "difference": diff,
            }
