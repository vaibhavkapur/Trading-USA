use crate::{domain::Result, store::Store};
use serde::Serialize;

#[derive(Debug, Serialize)]
pub struct Metrics {
    pub journal_events: i64,
    pub pending_outbox: i64,
    pub stream_records: i64,
    pub applied_events: i64,
    pub acknowledged_offset: i64,
    pub pending_deliveries: i64,
    pub unknown_orders: i64,
}
impl Store {
    pub fn metrics(&self) -> Result<Metrics> {
        Ok(self.db.query_row(
            "SELECT
            (SELECT count(*) FROM journal),
            (SELECT count(*) FROM outbox WHERE published=0),
            (SELECT count(*) FROM stream),
            (SELECT count(*) FROM inbox),
            ack,
            (SELECT count(*) FROM stream WHERE offset>consumer.ack),
            (SELECT count(*) FROM orders WHERE json_extract(body,'$.pending.unknown')=1)
            FROM consumer WHERE id=1",
            [],
            |r| {
                Ok(Metrics {
                    journal_events: r.get(0)?,
                    pending_outbox: r.get(1)?,
                    stream_records: r.get(2)?,
                    applied_events: r.get(3)?,
                    acknowledged_offset: r.get(4)?,
                    pending_deliveries: r.get(5)?,
                    unknown_orders: r.get(6)?,
                })
            },
        )?)
    }
}
