//! Deterministic local gateway. Routing is part of the inbox transaction so that
//! restarting between a decision and the stream acknowledgement is safe.
use crate::{
    domain::*,
    store::{append, history},
};
use rusqlite::Transaction;

pub(crate) fn route(tx: &Transaction<'_>, event: &OrderEvent) -> Result<()> {
    let mut decision = match event.change {
        Change::SubmitRequested { outcome, .. }
        | Change::CancelRequested { outcome }
        | Change::ReplaceRequested { outcome, .. } => outcome,
        _ => return Ok(()),
    };
    let order = history(tx, &event.order_id)?
        .ok_or_else(|| Error::Corrupt("request without order".into()))?;
    let Some(pending) = order
        .pending
        .filter(|p| p.request_version == event.version && !p.unknown)
    else {
        // A fill can close the order while a cancel or replacement is in flight.
        return Ok(());
    };
    if let Operation::Replace { shares } = pending.operation
        && order.filled > shares
        && decision == Outcome::Accept
    {
        decision = Outcome::Reject;
    }
    append(
        tx,
        &event.order_id,
        order.version,
        Change::GatewayReported {
            request_version: event.version,
            outcome: decision,
        },
    )?;
    Ok(())
}
