"""Append-only SQLite event journal with atomic stages and optimistic concurrency."""

import json
import sqlite3
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from .domain import SCHEMA, AgentTrace, ResearchError, canonical, digest, identifier, require

DDL = """
CREATE TABLE IF NOT EXISTS events (
 ticket TEXT NOT NULL, seq INTEGER NOT NULL, stage TEXT NOT NULL,
 body TEXT NOT NULL, hash TEXT NOT NULL, PRIMARY KEY(ticket, seq));
CREATE UNIQUE INDEX IF NOT EXISTS stage_once ON events(ticket, stage) WHERE stage != 'failure';
CREATE TRIGGER IF NOT EXISTS frozen_update BEFORE UPDATE ON events
 BEGIN SELECT RAISE(ABORT, 'immutable journal'); END;
CREATE TRIGGER IF NOT EXISTS frozen_delete BEFORE DELETE ON events
 BEGIN SELECT RAISE(ABORT, 'immutable journal'); END;
"""


class Store:
    def __init__(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=10)
        self.db.executescript(DDL)

    def tickets(self):
        return [row[0] for row in self.db.execute("SELECT DISTINCT ticket FROM events ORDER BY ticket")]

    def history(self, ticket):
        identifier(ticket)
        rows = self.db.execute(
            "SELECT seq,stage,body,hash FROM events WHERE ticket=? ORDER BY seq", (ticket,)
        )
        events = []
        for seq, stage, raw, checksum in rows:
            event = json.loads(raw)
            prior = events[-1]["hash"] if events else None
            require(
                event["schema_version"] == SCHEMA
                and seq == len(events) + 1
                and event["seq"] == seq
                and event["ticket"] == ticket
                and event["previous"] == prior
                and event["stage"] == stage
                and digest(event) == checksum,
                "audit integrity check failed",
            )
            events.append(dict(event, hash=checksum))
        return events

    def append(self, ticket, stage, actor, payload, history):
        identifier(ticket)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            current = self.history(ticket)
            existing = next((e for e in current if e["stage"] == stage), None)
            if existing and stage != "failure":
                require(existing["payload"] == payload, "immutable stage conflict")
                return existing
            require([e["hash"] for e in current] == [e["hash"] for e in history], "journal advanced; retry")
            previous = current[-1]["hash"] if current else None
            event = {
                "schema_version": SCHEMA,
                "ticket": ticket,
                "seq": len(current) + 1,
                "stage": stage,
                "recorded_at": datetime.now(timezone.utc).isoformat(),
                "previous": previous,
                "payload": payload,
                "trace": asdict(AgentTrace(actor, stage, [previous] if previous else [], digest(payload))),
            }
            checksum = digest(event)
            self.db.execute(
                "INSERT INTO events VALUES (?,?,?,?,?)",
                (ticket, event["seq"], stage, canonical(event), checksum),
            )
            return dict(event, hash=checksum)

    def register(self, ticket):
        return self.append(ticket.ticket_id, "ticket", "research-desk", asdict(ticket), [])

    def known(self, ticket):
        events = self.history(ticket)
        if not events:
            raise ResearchError("unknown ticket")
        return events
