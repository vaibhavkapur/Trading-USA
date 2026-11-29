"""One SQLite transaction serializes each operator action and its audit events."""

import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .tools import Refusal

SCHEMA = (
    "CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
    "CREATE TABLE proposals (hash TEXT PRIMARY KEY, conversation TEXT NOT NULL, request_id TEXT NOT NULL, request TEXT NOT NULL, body TEXT NOT NULL, decision TEXT NOT NULL, approval TEXT, UNIQUE(conversation,request_id))",
    "CREATE TABLE audit (seq INTEGER PRIMARY KEY, conversation TEXT NOT NULL, at TEXT NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL)",
    "CREATE INDEX audit_conversation ON audit(conversation,seq)",
    "CREATE TABLE orders (id TEXT PRIMARY KEY REFERENCES proposals(hash), symbol TEXT NOT NULL, side TEXT NOT NULL, receipt TEXT NOT NULL, acknowledged INTEGER NOT NULL)",
)


class Store:
    def __init__(self, path, start, clock=None):
        self.path = Path(path)
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path.touch(mode=0o600, exist_ok=True)
        self.clock = clock
        with self.transaction() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                for sql in SCHEMA:
                    db.execute(sql)
                db.executemany(
                    "INSERT INTO meta VALUES (?,?)",
                    [
                        ("enabled", "1"),
                        ("wall_start", datetime.now(timezone.utc).isoformat()),
                        ("replay_start", start.isoformat()),
                    ],
                )
                db.execute("PRAGMA user_version=1")
            elif version != 1:
                raise Refusal("unsupported_database_version")

    @contextmanager
    def transaction(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE")
            yield db

    def now(self, db):
        if self.clock:
            return self.clock()
        meta = dict(db.execute("SELECT key,value FROM meta"))
        elapsed = datetime.now(timezone.utc) - datetime.fromisoformat(
            meta["wall_start"]
        )
        return datetime.fromisoformat(meta["replay_start"]) + elapsed

    @contextmanager
    def action(self, conversation, kind, request=None):
        error = None
        with self.transaction() as db:
            now = self.now(db)
            if request is not None:
                record(db, conversation, now, "user", {"action": kind, **request})
            db.execute("SAVEPOINT work")
            try:
                yield db, now
            except Refusal as exc:
                db.execute("ROLLBACK TO work")
                record(
                    db,
                    conversation,
                    now,
                    "rejected",
                    {"action": kind, "reason": str(exc)},
                )
                error = exc
        if error is not None:
            raise error

    def history(self, conversation):
        with self.transaction() as db:
            rows = db.execute(
                "SELECT seq,at,kind,payload FROM audit WHERE conversation=? ORDER BY seq",
                (conversation,),
            )
            return [
                {
                    "version": 1,
                    "seq": r["seq"],
                    "at": r["at"],
                    "kind": r["kind"],
                    "payload": json.loads(r["payload"]),
                }
                for r in rows
            ]


def record(db, conversation, now, kind, payload):
    db.execute(
        "INSERT INTO audit(conversation,at,kind,payload) VALUES (?,?,?,?)",
        (
            conversation,
            now.isoformat(),
            kind,
            json.dumps({"version": 1, **payload}, sort_keys=True),
        ),
    )
