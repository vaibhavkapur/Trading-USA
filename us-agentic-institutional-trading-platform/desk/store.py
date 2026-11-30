"""Versioned journal and atomic read model. The simulated counterparty owns a separate DB."""

from contextlib import contextmanager, closing
import json
import sqlite3
from .common import (
    ACCOUNT,
    HOME,
    INITIAL_CASH,
    START_MS,
    DeskError,
    canonical,
    digest,
    require,
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS objects(kind TEXT, id TEXT, version INTEGER, body TEXT, PRIMARY KEY(kind,id));
CREATE TABLE IF NOT EXISTS journal(seq INTEGER PRIMARY KEY, body TEXT NOT NULL, hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS commands(actor TEXT, key TEXT, signature TEXT, response TEXT, PRIMARY KEY(actor,key));
"""
VENUE_SCHEMA = """CREATE TABLE IF NOT EXISTS receipts(
 child TEXT PRIMARY KEY, report TEXT NOT NULL)"""


def get(db, kind, key):
    row = db.execute(
        "SELECT body FROM objects WHERE kind=? AND id=?", (kind, key)
    ).fetchone()
    if not row:
        raise DeskError("NOT_FOUND")
    return json.loads(row[0])


def all_of(db, kind):
    return [
        json.loads(r[0])
        for r in db.execute(
            "SELECT body FROM objects WHERE kind=? ORDER BY rowid", (kind,)
        )
    ]


def event(db, kind, key, record, name, actor, cid, now, cause=None):
    old = db.execute(
        "SELECT version FROM objects WHERE kind=? AND id=?", (kind, key)
    ).fetchone()
    version = old[0] + 1 if old else 1
    prev = db.execute(
        "SELECT seq, hash FROM journal ORDER BY seq DESC LIMIT 1"
    ).fetchone()
    seq, parent = (prev[0] + 1, prev[1]) if prev else (1, "0" * 64)
    body = dict(
        schema_version=1,
        event_id=f"evt-{seq}",
        event_type=name,
        occurred_ms=now,
        recorded_ms=now,
        account=ACCOUNT,
        mode="simulation",
        actor=actor,
        correlation_id=cid,
        causation_id=cause or cid,
        kind=kind,
        aggregate_id=key,
        aggregate_version=version,
        previous_hash=parent,
        payload=record,
    )
    db.execute(
        "INSERT INTO journal VALUES(?,?,?)", (seq, canonical(body), digest(body))
    )
    db.execute(
        "INSERT INTO objects VALUES(?,?,?,?) ON CONFLICT(kind,id) DO UPDATE SET version=excluded.version,body=excluded.body",
        (kind, key, version, canonical(record)),
    )


class Store:
    def __init__(self, directory):
        self.directory = directory
        directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / "desk.sqlite"
        self.venue_path = directory / "venue.sqlite"
        with closing(sqlite3.connect(self.venue_path)) as v:
            v.execute(VENUE_SCHEMA)
            v.execute("""CREATE TABLE IF NOT EXISTS corrections(
                id TEXT PRIMARY KEY, parent TEXT NOT NULL, previous TEXT NOT NULL, revised TEXT NOT NULL)""")
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript(SCHEMA)
        with self.tx() as db:
            if not db.execute("SELECT 1 FROM journal LIMIT 1").fetchone():
                self.seed(db)

    def seed(self, db):
        policy = json.loads((HOME / "config/risk-v1.json").read_text())

        def add(kind, key, record):
            event(
                db, kind, key, record, "session.seed", "fixture", "session-v1", START_MS
            )

        add(
            "session",
            "clock",
            dict(now_ms=START_MS, kill=False, hold=False, policy=policy),
        )
        add(
            "account",
            ACCOUNT,
            dict(id=ACCOUNT, cash_cents=INITIAL_CASH, positions={}, fees_cents=0),
        )
        for symbol, mark in (("ALFA", 10002), ("BRAV", 5000)):
            add(
                "quote",
                symbol,
                dict(
                    symbol=symbol,
                    sequence=1,
                    at_ms=START_MS,
                    bid_cents=mark - 1,
                    ask_cents=mark + 1,
                    valid=True,
                    source="synthetic-equities-v1",
                    depth={"EAST": 48, "WEST": 140},
                ),
            )

    @contextmanager
    def tx(self, write=True):
        with closing(sqlite3.connect(self.path, timeout=20)) as db:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            with db:
                yield db

    def replay(self):
        with self.tx(False) as db:
            return replay(db)


def replay(db):
    reconstructed = {}
    parent = "0" * 64
    for seq, raw, hash_ in db.execute("SELECT seq,body,hash FROM journal ORDER BY seq"):
        e = json.loads(raw)
        key = (e["kind"], e["aggregate_id"])
        version = reconstructed.get(key, (0, None))[0] + 1
        require(
            e["event_id"] == f"evt-{seq}"
            and e["previous_hash"] == parent
            and digest(e) == hash_
            and e["aggregate_version"] == version,
            "JOURNAL_DIVERGENCE",
        )
        reconstructed[key] = (version, e["payload"])
        parent = hash_
    current = {
        (k, i): (v, json.loads(b)) for k, i, v, b in db.execute("SELECT * FROM objects")
    }
    require(reconstructed == current, "PROJECTION_DIVERGENCE")
    return {"objects": len(current), "head_hash": parent, "status": "matched"}
