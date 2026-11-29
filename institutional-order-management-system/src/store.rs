use crate::domain::*;
use rusqlite::{Connection, OptionalExtension, Transaction, TransactionBehavior, params};
use serde::{Serialize, de::DeserializeOwned};
use std::{
    path::Path,
    time::{Duration, SystemTime, UNIX_EPOCH},
};

pub struct Store {
    pub(crate) db: Connection,
}

#[derive(Debug, Clone, Copy, Serialize)]
pub struct OutboxRecord {
    pub event_id: i64,
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Boundary {
    Published,
    Applied,
}

pub(crate) fn load_model<T: DeserializeOwned>(
    db: &Connection,
    query: &str,
    key: &str,
) -> Result<Option<T>> {
    let raw: Option<String> = db.query_row(query, [key], |r| r.get(0)).optional()?;
    raw.map(|raw| Ok(serde_json::from_str(&raw)?)).transpose()
}

pub(crate) fn decode_event(row: &rusqlite::Row<'_>) -> rusqlite::Result<Result<OrderEvent>> {
    let schema_version = row.get(0)?;
    if schema_version != SCHEMA {
        return Ok(Err(Error::Corrupt("unsupported event schema".into())));
    }
    let raw: String = row.get(5)?;
    let change = match serde_json::from_str(&raw) {
        Ok(change) => change,
        Err(e) => return Ok(Err(e.into())),
    };
    Ok(Ok(OrderEvent {
        schema_version,
        event_id: row.get(1)?,
        order_id: row.get(2)?,
        version: row.get(3)?,
        occurred_at_unix_ms: row.get(4)?,
        change,
    }))
}
pub(crate) const COLUMNS: &str =
    "schema_version,event_id,order_id,version,occurred_at_unix_ms,change";

pub(crate) fn event(db: &Connection, id: i64) -> Result<OrderEvent> {
    db.query_row(
        &format!("SELECT {COLUMNS} FROM journal WHERE event_id=?"),
        [id],
        decode_event,
    )?
}
pub(crate) fn history(db: &Connection, order_id: &str) -> Result<Option<OrderAggregate>> {
    let mut stmt = db.prepare(&format!(
        "SELECT {COLUMNS} FROM journal WHERE order_id=? ORDER BY version"
    ))?;
    let mut last = None;
    for row in stmt.query_map([order_id], decode_event)? {
        let e = row??;
        last = Some(apply(last, e.version, &e.change)?);
    }
    Ok(last)
}
fn now_ms() -> Result<i64> {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .ok()
        .and_then(|d| d.as_millis().try_into().ok())
        .ok_or_else(|| Error::Invalid("UTC clock out of range".into()))
}
pub(crate) fn append(
    tx: &Transaction<'_>,
    order_id: &str,
    expected: i64,
    change: Change,
) -> Result<OrderEvent> {
    let current = history(tx, order_id)?;
    if current.as_ref().map_or(0, |o| o.version) != expected {
        return Err(Error::Conflict("stale expected_version".into()));
    }
    let version = expected
        .checked_add(1)
        .ok_or_else(|| Error::Conflict("version exhausted".into()))?;
    apply(current, version, &change)?;
    let ts = now_ms()?;
    let exec = match &change {
        Change::Filled { fill } => Some(&fill.exec_id),
        _ => None,
    };
    tx.execute("INSERT INTO journal(schema_version,order_id,version,occurred_at_unix_ms,change,exec_id) VALUES(?,?,?,?,?,?)",
        params![SCHEMA,order_id,version,ts,serde_json::to_string(&change)?,exec])?;
    let id = tx.last_insert_rowid();
    tx.execute("INSERT INTO outbox(event_id) VALUES(?)", [id])?;
    Ok(OrderEvent {
        schema_version: SCHEMA,
        event_id: id,
        order_id: order_id.into(),
        version,
        occurred_at_unix_ms: ts,
        change,
    })
}

impl Store {
    pub fn open(path: impl AsRef<Path>) -> Result<Self> {
        let mut db = Connection::open(path)?;
        db.busy_timeout(Duration::from_secs(5))?;
        db.execute_batch(
            "PRAGMA foreign_keys=ON; PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL;",
        )?;
        let tx = db.transaction_with_behavior(TransactionBehavior::Immediate)?;
        match tx.query_row("PRAGMA user_version", [], |r| r.get::<_, i64>(0))? {
            0 => tx.execute_batch(include_str!("schema.sql"))?,
            1 => {}
            v => return Err(Error::Corrupt(format!("unsupported database version {v}"))),
        }
        tx.commit()?;
        Ok(Self { db })
    }
    pub fn command(&mut self, r: &Request) -> Result<OrderEvent> {
        if r.schema_version != SCHEMA
            || !identifier(&r.client_key)
            || !identifier(&r.order_id)
            || r.expected_version < 0
        {
            return Err(Error::Invalid(
                "invalid envelope, identifier or schema version".into(),
            ));
        }
        let tx = self
            .db
            .transaction_with_behavior(TransactionBehavior::Immediate)?;
        let body = serde_json::to_string(r)?;
        let receipt: Option<(String, i64)> = tx
            .query_row(
                "SELECT request,event_id FROM receipts WHERE client_key=?",
                [&r.client_key],
                |row| Ok((row.get(0)?, row.get(1)?)),
            )
            .optional()?;
        if let Some((original, id)) = receipt {
            if original != body {
                return Err(Error::Conflict(
                    "client_key reused with different request".into(),
                ));
            }
            return event(&tx, id);
        }
        let change = Change::from(&r.command);
        let existing = if let Change::Filled { fill } = &change {
            tx.query_row(
                "SELECT event_id FROM journal WHERE exec_id=?",
                [&fill.exec_id],
                |row| row.get::<_, i64>(0),
            )
            .optional()?
        } else {
            None
        };
        let result = if let Some(id) = existing {
            let old = event(&tx, id)?;
            if old.order_id != r.order_id || old.change != change {
                return Err(Error::Conflict("conflicting exec_id".into()));
            }
            old
        } else {
            append(&tx, &r.order_id, r.expected_version, change)?
        };
        tx.execute(
            "INSERT INTO receipts VALUES(?,?,?)",
            params![r.client_key, body, result.event_id],
        )?;
        tx.commit()?;
        Ok(result)
    }
    pub fn order(&self, id: &str) -> Result<Option<OrderAggregate>> {
        load_model(&self.db, "SELECT body FROM orders WHERE order_id=?", id)
    }
    fn publish(&mut self) -> Result<Option<OutboxRecord>> {
        let tx = self
            .db
            .transaction_with_behavior(TransactionBehavior::Immediate)?;
        let id: Option<i64> = tx
            .query_row(
                "SELECT event_id FROM outbox WHERE published=0 ORDER BY event_id LIMIT 1",
                [],
                |r| r.get(0),
            )
            .optional()?;
        if let Some(id) = id {
            tx.execute("INSERT INTO stream(event_id) VALUES(?)", [id])?;
        }
        tx.commit()?;
        Ok(id.map(|event_id| OutboxRecord { event_id }))
    }
    fn consume(&mut self) -> Result<Option<i64>> {
        let tx = self
            .db
            .transaction_with_behavior(TransactionBehavior::Immediate)?;
        let next: Option<(i64, i64)> = tx
            .query_row(
                "SELECT offset,event_id FROM stream
             WHERE offset>(SELECT ack FROM consumer WHERE id=1)
             ORDER BY offset LIMIT 1",
                [],
                |row| Ok((row.get(0)?, row.get(1)?)),
            )
            .optional()?;
        if let Some((_, id)) = next
            && tx.execute("INSERT OR IGNORE INTO inbox VALUES(?)", [id])? == 1
        {
            let prior: i64 = tx.query_row(
                "SELECT coalesce(max(event_id),0) FROM inbox WHERE event_id<>?",
                [id],
                |r| r.get(0),
            )?;
            if id != prior + 1 {
                return Err(Error::Corrupt(format!(
                    "out-of-order event {id} after {prior}"
                )));
            }
            let e = event(&tx, id)?;
            project(&tx, &e)?;
            crate::gateway::route(&tx, &e)?;
        }
        tx.commit()?;
        Ok(next.map(|(offset, _)| offset))
    }
    pub fn tick(&mut self, mut boundary: impl FnMut(Boundary) -> Result<()>) -> Result<bool> {
        let published = self.publish()?;
        if let Some(record) = published {
            boundary(Boundary::Published)?;
            self.db.execute(
                "UPDATE outbox SET published=1 WHERE event_id=?",
                [record.event_id],
            )?;
        }
        let offset = self.consume()?;
        if let Some(offset) = offset {
            boundary(Boundary::Applied)?;
            self.db
                .execute("UPDATE consumer SET ack=max(ack,?) WHERE id=1", [offset])?;
        }
        Ok(published.is_some() || offset.is_some())
    }
    pub fn drain(&mut self) -> Result<()> {
        while self.tick(|_| Ok(()))? {}
        Ok(())
    }
}
pub(crate) fn project(tx: &Transaction<'_>, e: &OrderEvent) -> Result<()> {
    let current = load_model(tx, "SELECT body FROM orders WHERE order_id=?", &e.order_id)?;
    let next = apply(current, e.version, &e.change)?;
    if let Change::Filled { fill } = &e.change {
        crate::projection::project_fill(tx, &next, fill)?;
    }
    tx.execute(
        "INSERT INTO orders VALUES(?,?) ON CONFLICT(order_id) DO UPDATE SET body=excluded.body",
        params![e.order_id, serde_json::to_string(&next)?],
    )?;
    Ok(())
}
