//! One SQLite write transaction is the serialization point across threads and processes.
use crate::{domain::*, evaluate::evaluate};
use rusqlite::{
    Connection, OpenFlags, OptionalExtension, Transaction, TransactionBehavior, params,
};
use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::{path::Path, sync::Mutex, time::Duration};
use thiserror::Error;

#[derive(Debug, Error)]
pub enum Error {
    #[error("cannot create risk store: {0}")]
    Create(#[from] std::io::Error),
    #[error("risk store unavailable: {0}")]
    Storage(#[from] rusqlite::Error),
    #[error("invalid serialized contract: {0}")]
    Json(#[from] serde_json::Error),
    #[error("{0}")]
    Invalid(&'static str),
}
pub type Result<T> = std::result::Result<T, Error>;

pub struct Store {
    connection: Mutex<Connection>,
}

#[derive(Debug, Serialize, Deserialize)]
pub struct AuditRecord {
    pub schema_version: u32,
    pub sequence: i64,
    pub at_ms: u64,
    pub policy_version: u32,
    pub kind: String,
    pub actor: String,
    pub input: Value,
    pub result: Value,
}

pub(crate) struct Entry {
    pub kind: String,
    pub actor: String,
    pub object_id: String,
    pub account: String,
    pub input: Value,
    pub result: Value,
}

impl Entry {
    fn append(&self, tx: &Transaction<'_>, now: u64, version: u32) -> Result<()> {
        tx.execute("INSERT INTO audit(at_ms,version,kind,actor,object_id,account,input,result) VALUES(?,?,?,?,?,?,?,?)",
            params![now as i64,version,self.kind,self.actor,self.object_id,self.account,self.input.to_string(),self.result.to_string()])?;
        Ok(())
    }
}

fn validate(ledger: &Ledger) -> Result<()> {
    if !ledger.policy.valid()
        || !ledger.snapshot.valid()
        || ledger
            .switches
            .accounts
            .iter()
            .any(|a| !ledger.snapshot.accounts.contains_key(a))
    {
        return Err(Error::Invalid(
            "invalid policy, scope or snapshot in risk store",
        ));
    }
    for (id, r) in &ledger.reservations {
        if !valid_id(id)
            || *id != r.order.id
            || r.remaining == 0
            || r.remaining > r.order.quantity
            || r.order.limit_cents.0 <= 0
            || !valid_symbol(&r.order.symbol)
            || !ledger.snapshot.accounts.contains_key(&r.order.account)
        {
            return Err(Error::Invalid("invalid reservation in risk store"));
        }
    }
    Ok(())
}

fn read(tx: &Connection) -> Result<Ledger> {
    let raw: String = tx.query_row(
        "SELECT document FROM ledger WHERE id=1 AND schema_version=1",
        [],
        |r| r.get(0),
    )?;
    let ledger = serde_json::from_str(&raw)?;
    validate(&ledger)?;
    Ok(ledger)
}

impl Store {
    pub fn memory(policy: RiskPolicy, snapshot: ExposureSnapshot) -> Result<Self> {
        Self::initialize(Connection::open_in_memory()?, policy, snapshot)
    }
    pub fn create(path: &Path, policy: RiskPolicy, snapshot: ExposureSnapshot) -> Result<Self> {
        // Claim the name exclusively; replay must never append to a prior session.
        let _new_file = std::fs::File::create_new(path)?;
        let connection = Connection::open_with_flags(path, OpenFlags::SQLITE_OPEN_READ_WRITE)?;
        Self::initialize(connection, policy, snapshot)
    }
    pub fn open(path: &Path) -> Result<Self> {
        let conn = Connection::open_with_flags(path, OpenFlags::SQLITE_OPEN_READ_WRITE)?;
        Self::existing(conn)
    }
    pub fn read_only(path: &Path) -> Result<Self> {
        Self::existing(Connection::open_with_flags(
            path,
            OpenFlags::SQLITE_OPEN_READ_ONLY,
        )?)
    }
    fn existing(conn: Connection) -> Result<Self> {
        conn.busy_timeout(Duration::from_secs(5))?;
        read(&conn)?;
        Ok(Self {
            connection: Mutex::new(conn),
        })
    }
    fn initialize(
        mut conn: Connection,
        policy: RiskPolicy,
        snapshot: ExposureSnapshot,
    ) -> Result<Self> {
        let ledger = Ledger {
            policy,
            snapshot,
            reservations: Default::default(),
            switches: Default::default(),
            inconsistent: false,
            last_ms: 0,
        };
        validate(&ledger)?;
        let tx = conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        tx.execute_batch("CREATE TABLE ledger(id INTEGER PRIMARY KEY CHECK(id=1), schema_version INTEGER NOT NULL, document TEXT NOT NULL);
          CREATE TABLE audit(seq INTEGER PRIMARY KEY, at_ms INTEGER NOT NULL, version INTEGER NOT NULL, kind TEXT NOT NULL,
             actor TEXT NOT NULL, object_id TEXT NOT NULL, account TEXT NOT NULL, input TEXT NOT NULL, result TEXT NOT NULL);
          CREATE INDEX audit_id ON audit(kind,object_id);
          CREATE INDEX audit_rate ON audit(kind,account,at_ms);")?;
        tx.execute(
            "INSERT INTO ledger VALUES(1,1,?)",
            [serde_json::to_string(&ledger)?],
        )?;
        // Sequence one captures the exact baseline required to explain later decisions.
        Entry {
            kind: "initialize".into(),
            actor: "replay_host".into(),
            object_id: String::new(),
            account: String::new(),
            input: serde_json::json!({"policy":ledger.policy,"snapshot":ledger.snapshot}),
            result: Value::String("READY".into()),
        }
        .append(&tx, 0, ledger.policy.version)?;
        tx.commit()?;
        Ok(Self {
            connection: Mutex::new(conn),
        })
    }
    fn lock(&self) -> Result<std::sync::MutexGuard<'_, Connection>> {
        self.connection
            .lock()
            .map_err(|_| Error::Invalid("risk store lock poisoned"))
    }
    pub fn ledger(&self) -> Result<Ledger> {
        let conn = self.lock()?;
        read(&conn)
    }
    pub(crate) fn transact<T>(
        &self,
        now: u64,
        f: impl FnOnce(&Transaction<'_>, &mut Ledger) -> Result<(T, Entry)>,
    ) -> Result<T> {
        if now > i64::MAX as u64 {
            return Err(Error::Invalid("timestamp outside SQLite integer range"));
        }
        let mut conn = self.lock()?;
        let tx = conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        let mut ledger = read(&tx)?;
        let (answer, entry) = f(&tx, &mut ledger)?;
        entry.append(&tx, now, ledger.policy.version)?;
        tx.execute(
            "UPDATE ledger SET document=? WHERE id=1",
            [serde_json::to_string(&ledger)?],
        )?;
        tx.commit()?;
        Ok(answer)
    }

    pub fn submit(&self, now: u64, order: &OrderIntent) -> Result<RiskDecision> {
        self.transact(now, |tx, ledger| {
            let duplicate = tx.query_row(
                "SELECT EXISTS(SELECT 1 FROM audit WHERE kind='order' AND object_id=?)",
                [&order.id], |r| r.get(0),
            )?;
            // (now - window, now], including a timestamp of zero near Unix epoch.
            let oldest = now.saturating_sub(ledger.policy.rate_window_ms - 1);
            let attempts: i64 = tx.query_row(
                "SELECT count(*) FROM audit WHERE kind='order' AND account=? AND at_ms BETWEEN ? AND ?",
                params![order.account, oldest as i64, now as i64], |r| r.get(0),
            )?;
            let decision = evaluate(ledger, order, now, duplicate, attempts as u64);
            ledger.last_ms = ledger.last_ms.max(now);
            if decision.allowed {
                ledger.reservations.insert(order.id.clone(), Reservation {
                    order: order.clone(), remaining: order.quantity
                });
            }
            let entry = Entry {
                kind: "order".into(), actor: "order_gateway".into(), object_id: order.id.clone(),
                account: order.account.clone(), input: serde_json::to_value(order)?,
                result: serde_json::to_value(&decision)?,
            };
            Ok((decision, entry))
        })
    }

    pub fn confirm(&self, now: u64, event: &ExecutionEvent) -> Result<EventStatus> {
        self.transact(now, |tx, ledger| {
            let input = serde_json::to_value(event)?;
            let previous: Option<(String, String)> = tx.query_row(
                "SELECT input,result FROM audit WHERE kind='execution' AND object_id=? ORDER BY seq LIMIT 1",
                [&event.id], |r| Ok((r.get(0)?, r.get(1)?)),
            ).optional()?;
            let status = if let Some((raw, outcome)) = previous {
                let matches = serde_json::from_str::<Value>(&raw)? == input;
                if matches && serde_json::from_str::<EventStatus>(&outcome)? == EventStatus::Applied {
                    EventStatus::Duplicate
                } else { EventStatus::Inconsistent }
            } else if now < ledger.last_ms || !valid_id(&event.id) || !apply_execution(ledger, event) {
                EventStatus::Inconsistent
            } else { EventStatus::Applied };
            if status == EventStatus::Inconsistent { ledger.inconsistent = true; }
            if status == EventStatus::Applied { ledger.last_ms = now; }
            let entry = Entry {
                kind: "execution".into(), actor: "execution_feed".into(), object_id: event.id.clone(),
                account: String::new(), input, result: serde_json::to_value(&status)?,
            };
            Ok((status, entry))
        })
    }

    pub fn audit(&self) -> Result<Vec<AuditRecord>> {
        let conn = self.lock()?;
        let mut query = conn
            .prepare("SELECT seq,at_ms,version,kind,actor,input,result FROM audit ORDER BY seq")?;
        let mut rows = query.query([])?;
        let mut records = Vec::new();
        while let Some(r) = rows.next()? {
            records.push(AuditRecord {
                schema_version: 1,
                sequence: r.get(0)?,
                at_ms: u64::try_from(r.get::<_, i64>(1)?)
                    .map_err(|_| Error::Invalid("negative audit timestamp"))?,
                policy_version: r.get(2)?,
                kind: r.get(3)?,
                actor: r.get(4)?,
                input: serde_json::from_str(&r.get::<_, String>(5)?)?,
                result: serde_json::from_str(&r.get::<_, String>(6)?)?,
            });
        }
        Ok(records)
    }
}

fn apply_execution(l: &mut Ledger, e: &ExecutionEvent) -> bool {
    let Some(r) = l.reservations.get_mut(&e.order_id) else {
        return false;
    };
    if let Confirmation::Fill { quantity } = e.confirmation {
        if quantity == 0 || quantity > r.remaining {
            return false;
        }
        let positions = &mut l
            .snapshot
            .accounts
            .get_mut(&r.order.account)
            .expect("validated reservation account")
            .positions;
        let before = positions.get(&r.order.symbol).copied().unwrap_or_default();
        let delta = match r.order.side {
            Side::Buy => i64::from(quantity),
            Side::Sell => -i64::from(quantity),
        };
        let Some(after) = before.checked_add(delta) else {
            return false;
        };
        positions.insert(r.order.symbol.clone(), after);
        r.remaining -= quantity;
        if r.remaining > 0 {
            return true;
        }
    }
    l.reservations.remove(&e.order_id);
    true
}
