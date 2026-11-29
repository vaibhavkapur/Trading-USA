use crate::{
    domain::*,
    store::{COLUMNS, Store, decode_event, load_model, project},
};
use rusqlite::{Connection, OptionalExtension, TransactionBehavior, params};
use serde::{Deserialize, Serialize, de::DeserializeOwned};
use std::collections::{BTreeMap, BTreeSet};

#[derive(Clone, Debug, Default, Serialize, Deserialize, PartialEq, Eq)]
pub struct Position {
    pub shares: i128,
    pub cash_cents: i128,
    pub fees_cents: i128,
}
impl Position {
    pub(crate) fn book(&mut self, side: Side, fill: &Fill) {
        let quantity = i128::from(fill.shares) * if side == Side::Buy { 1 } else { -1 };
        self.shares += quantity;
        self.cash_cents -= quantity * i128::from(fill.price_cents) + i128::from(fill.fee_cents);
        self.fees_cents += i128::from(fill.fee_cents);
    }
}
pub(crate) fn project_fill(db: &Connection, o: &OrderAggregate, f: &Fill) -> Result<()> {
    let mut pos: Position =
        load_model(db, "SELECT body FROM positions WHERE symbol=?", &o.symbol)?.unwrap_or_default();
    pos.book(o.side, f);
    db.execute(
        "INSERT INTO positions VALUES(?,?) ON CONFLICT(symbol) DO UPDATE SET body=excluded.body",
        params![o.symbol, serde_json::to_string(&pos)?],
    )?;
    Ok(())
}
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct Book {
    pub schema_version: u8,
    pub as_of_event: i64,
    pub orders: BTreeMap<String, OrderAggregate>,
    pub positions: BTreeMap<String, Position>,
}
fn models<T: DeserializeOwned>(db: &Connection, sql: &str) -> Result<BTreeMap<String, T>> {
    let mut stmt = db.prepare(sql)?;
    let mut models = BTreeMap::new();
    let mut rows = stmt.query([])?;
    while let Some(row) = rows.next()? {
        models.insert(
            row.get(0)?,
            serde_json::from_str(&row.get::<_, String>(1)?)?,
        );
    }
    Ok(models)
}
fn watermark(db: &Connection) -> Result<i64> {
    Ok(
        db.query_row("SELECT coalesce(max(event_id),0) FROM inbox", [], |r| {
            r.get(0)
        })?,
    )
}
fn read_book(db: &Connection) -> Result<Book> {
    Ok(Book {
        schema_version: SCHEMA,
        as_of_event: watermark(db)?,
        orders: models(db, "SELECT order_id,body FROM orders")?,
        positions: models(db, "SELECT symbol,body FROM positions")?,
    })
}
fn journal_range(
    db: &Connection,
    from: i64,
    through: i64,
    mut visit: impl FnMut(OrderEvent) -> Result<()>,
) -> Result<()> {
    let mut stmt = db.prepare(&format!(
        "SELECT {COLUMNS} FROM journal WHERE event_id>? AND event_id<=? ORDER BY event_id"
    ))?;
    let rows = stmt.query_map([from, through], decode_event)?;
    let mut cursor = from;
    for row in rows {
        let e = row??;
        if e.event_id != cursor + 1 {
            return Err(Error::Corrupt("gap in journal".into()));
        }
        cursor = e.event_id;
        visit(e)?;
    }
    if cursor != through {
        return Err(Error::Corrupt("incomplete journal".into()));
    }
    Ok(())
}
impl Store {
    pub fn state(&mut self) -> Result<Book> {
        let tx = self.db.transaction()?;
        let book = read_book(&tx)?;
        tx.commit()?;
        Ok(book)
    }
    /// Independent fold of the complete authoritative journal, including events in flight.
    pub fn replay(&mut self) -> Result<Book> {
        let tx = self.db.transaction()?;
        let head = tx.query_row("SELECT coalesce(max(event_id),0) FROM journal", [], |r| {
            r.get(0)
        })?;
        let mut book = Book {
            schema_version: SCHEMA,
            as_of_event: head,
            orders: BTreeMap::new(),
            positions: BTreeMap::new(),
        };
        journal_range(&tx, 0, head, |e| {
            let next = apply(book.orders.remove(&e.order_id), e.version, &e.change)?;
            if let Change::Filled { fill } = &e.change {
                book.positions
                    .entry(next.symbol.clone())
                    .or_default()
                    .book(next.side, fill);
            }
            book.orders.insert(e.order_id, next);
            Ok(())
        })?;
        tx.commit()?;
        Ok(book)
    }
    pub fn snapshot(&mut self) -> Result<i64> {
        let tx = self
            .db
            .transaction_with_behavior(TransactionBehavior::Immediate)?;
        let book = read_book(&tx)?;
        tx.execute(
            "INSERT INTO snapshot VALUES(1,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body",
            [serde_json::to_string(&book)?],
        )?;
        tx.commit()?;
        Ok(book.as_of_event)
    }
    pub fn rebuild(&mut self, use_snapshot: bool) -> Result<i64> {
        let tx = self
            .db
            .transaction_with_behavior(TransactionBehavior::Immediate)?;
        let through = watermark(&tx)?;
        let raw: Option<String> = if use_snapshot {
            tx.query_row("SELECT body FROM snapshot WHERE id=1", [], |r| r.get(0))
                .optional()?
        } else {
            None
        };
        tx.execute("DELETE FROM orders", [])?;
        tx.execute("DELETE FROM positions", [])?;
        let from = if let Some(raw) = raw {
            let book: Book = serde_json::from_str(&raw)?;
            if book.schema_version != SCHEMA || !(0..=through).contains(&book.as_of_event) {
                return Err(Error::Corrupt("invalid snapshot header".into()));
            }
            for (id, o) in book.orders {
                tx.execute(
                    "INSERT INTO orders VALUES(?,?)",
                    params![id, serde_json::to_string(&o)?],
                )?;
            }
            for (symbol, p) in book.positions {
                tx.execute(
                    "INSERT INTO positions VALUES(?,?)",
                    params![symbol, serde_json::to_string(&p)?],
                )?;
            }
            book.as_of_event
        } else {
            0
        };
        journal_range(&tx, from, through, |e| project(&tx, &e))?;
        tx.commit()?;
        Ok(through)
    }
}
#[derive(Debug, Deserialize, Serialize, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
pub struct BrokerOrder {
    pub status: Status,
    pub filled: i64,
    pub open_shares: i64,
}
#[derive(Debug, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct Statement {
    pub schema_version: u8,
    pub as_of_event: i64,
    pub orders: BTreeMap<String, BrokerOrder>,
    pub shares_by_symbol: BTreeMap<String, i128>,
    pub cash_cents: i128,
    pub fees_cents: i128,
}
#[derive(Debug, Serialize, PartialEq)]
pub struct ReconciliationBreak {
    pub field: String,
    pub ledger: Option<serde_json::Value>,
    pub broker: Option<serde_json::Value>,
}
fn compare<T: Serialize + PartialEq>(
    breaks: &mut Vec<ReconciliationBreak>,
    field: String,
    ledger: Option<&T>,
    broker: Option<&T>,
) -> Result<()> {
    if ledger != broker {
        breaks.push(ReconciliationBreak {
            field,
            ledger: ledger.map(serde_json::to_value).transpose()?,
            broker: broker.map(serde_json::to_value).transpose()?,
        });
    }
    Ok(())
}
impl Book {
    pub fn reconcile(&self, s: &Statement) -> Result<Vec<ReconciliationBreak>> {
        if s.schema_version != SCHEMA {
            return Err(Error::Invalid("unsupported statement schema".into()));
        }
        if s.as_of_event != self.as_of_event {
            return Err(Error::Conflict(
                "statement and projection cutoffs differ".into(),
            ));
        }
        let mut breaks = Vec::new();
        for key in self
            .orders
            .keys()
            .chain(s.orders.keys())
            .collect::<BTreeSet<_>>()
        {
            let local = self.orders.get(key).map(|o| BrokerOrder {
                status: o.status,
                filled: o.filled,
                open_shares: o.open_shares(),
            });
            compare(
                &mut breaks,
                format!("orders.{key}"),
                local.as_ref(),
                s.orders.get(key),
            )?;
        }
        for key in self
            .positions
            .keys()
            .chain(s.shares_by_symbol.keys())
            .collect::<BTreeSet<_>>()
        {
            compare(
                &mut breaks,
                format!("shares_by_symbol.{key}"),
                self.positions.get(key).map(|p| &p.shares),
                s.shares_by_symbol.get(key),
            )?;
        }
        let cash = self.positions.values().map(|p| p.cash_cents).sum::<i128>();
        let fees = self.positions.values().map(|p| p.fees_cents).sum::<i128>();
        compare(
            &mut breaks,
            "cash_cents".into(),
            Some(&cash),
            Some(&s.cash_cents),
        )?;
        compare(
            &mut breaks,
            "fees_cents".into(),
            Some(&fees),
            Some(&s.fees_cents),
        )?;
        Ok(breaks)
    }
}
