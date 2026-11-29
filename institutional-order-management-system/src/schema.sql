CREATE TABLE journal (
    event_id INTEGER PRIMARY KEY, schema_version INTEGER NOT NULL CHECK(schema_version=1),
    order_id TEXT NOT NULL, version INTEGER NOT NULL, occurred_at_unix_ms INTEGER NOT NULL,
    change TEXT NOT NULL, exec_id TEXT UNIQUE, UNIQUE(order_id, version)
);
CREATE TABLE receipts (
    client_key TEXT PRIMARY KEY, request TEXT NOT NULL, event_id INTEGER NOT NULL REFERENCES journal
);
CREATE TABLE outbox (event_id INTEGER PRIMARY KEY REFERENCES journal, published INTEGER NOT NULL DEFAULT 0);
CREATE INDEX unsent ON outbox(event_id) WHERE published=0;
CREATE TABLE stream (offset INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES journal);
CREATE TABLE inbox (event_id INTEGER PRIMARY KEY REFERENCES journal);
CREATE TABLE consumer (id INTEGER PRIMARY KEY CHECK(id=1), ack INTEGER NOT NULL);
INSERT INTO consumer VALUES(1,0);
CREATE TABLE orders (order_id TEXT PRIMARY KEY, body TEXT NOT NULL);
CREATE TABLE positions (symbol TEXT PRIMARY KEY, body TEXT NOT NULL);
CREATE TABLE snapshot (id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL);
PRAGMA user_version = 1;
