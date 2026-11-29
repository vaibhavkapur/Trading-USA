use serde::{Deserialize, Serialize};
use thiserror::Error;

pub const SCHEMA: u8 = 1;
pub const MAX_QTY: i64 = 1_000_000;
const MAX_CENTS: i64 = 1_000_000_000;

#[derive(Debug, Error)]
pub enum Error {
    #[error("invalid input: {0}")]
    Invalid(String),
    #[error("conflict: {0}")]
    Conflict(String),
    #[error("inconsistent data: {0}")]
    Corrupt(String),
    #[error("database: {0}")]
    Database(#[from] rusqlite::Error),
    #[error("serialization: {0}")]
    Codec(#[from] serde_json::Error),
    #[error("I/O: {0}")]
    Io(#[from] std::io::Error),
}
pub type Result<T> = std::result::Result<T, Error>;

pub fn identifier(s: &str) -> bool {
    (1..=64).contains(&s.len())
        && s.bytes()
            .all(|b| b.is_ascii_alphanumeric() || b"-_.".contains(&b))
}
fn quantity(n: i64) -> bool {
    (1..=MAX_QTY).contains(&n)
}
fn conflict(msg: &str) -> Error {
    Error::Conflict(msg.into())
}

#[derive(Clone, Copy, Debug, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "snake_case")]
pub enum Side {
    Buy,
    Sell,
}
#[derive(Clone, Copy, Debug, Default, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "snake_case")]
pub enum Outcome {
    #[default]
    Accept,
    Reject,
    Unknown,
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
pub struct Fill {
    pub exec_id: String,
    pub shares: i64,
    pub price_cents: i64,
    pub fee_cents: i64,
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
#[serde(tag = "kind", rename_all = "snake_case", deny_unknown_fields)]
pub enum OrderCommand {
    Submit {
        symbol: String,
        side: Side,
        shares: i64,
        #[serde(default)]
        outcome: Outcome,
    },
    Cancel {
        #[serde(default)]
        outcome: Outcome,
    },
    Replace {
        shares: i64,
        #[serde(default)]
        outcome: Outcome,
    },
    Fill {
        fill: Fill,
    },
    Resolve {
        request_version: i64,
        outcome: Outcome,
    },
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
pub struct Request {
    pub schema_version: u8,
    pub client_key: String,
    pub order_id: String,
    pub expected_version: i64,
    pub command: OrderCommand,
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
#[serde(tag = "type", rename_all = "snake_case")]
pub enum Change {
    SubmitRequested {
        symbol: String,
        side: Side,
        shares: i64,
        outcome: Outcome,
    },
    CancelRequested {
        outcome: Outcome,
    },
    ReplaceRequested {
        shares: i64,
        outcome: Outcome,
    },
    GatewayReported {
        request_version: i64,
        outcome: Outcome,
    },
    Filled {
        fill: Fill,
    },
}
impl From<&OrderCommand> for Change {
    fn from(command: &OrderCommand) -> Self {
        match command.clone() {
            OrderCommand::Submit {
                symbol,
                side,
                shares,
                outcome,
            } => Self::SubmitRequested {
                symbol,
                side,
                shares,
                outcome,
            },
            OrderCommand::Cancel { outcome } => Self::CancelRequested { outcome },
            OrderCommand::Replace { shares, outcome } => Self::ReplaceRequested { shares, outcome },
            OrderCommand::Resolve {
                request_version,
                outcome,
            } => Self::GatewayReported {
                request_version,
                outcome,
            },
            OrderCommand::Fill { fill } => Self::Filled { fill },
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct OrderEvent {
    pub schema_version: u8,
    pub event_id: i64,
    pub order_id: String,
    pub version: i64,
    pub occurred_at_unix_ms: i64,
    pub change: Change,
}

#[derive(Clone, Copy, Debug, Serialize, Deserialize, PartialEq, Eq)]
#[serde(tag = "kind", rename_all = "snake_case")]
pub enum Operation {
    Submit,
    Cancel,
    Replace { shares: i64 },
}
#[derive(Clone, Copy, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct Pending {
    pub operation: Operation,
    pub request_version: i64,
    pub unknown: bool,
}
#[derive(Clone, Copy, Debug, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "snake_case")]
pub enum Status {
    PendingSubmit,
    Working,
    PartiallyFilled,
    Filled,
    Canceled,
    Rejected,
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct OrderAggregate {
    pub symbol: String,
    pub side: Side,
    pub shares: i64,
    pub filled: i64,
    pub canceled: i64,
    pub status: Status,
    pub pending: Option<Pending>,
    pub version: i64,
}
impl OrderAggregate {
    pub fn open_shares(&self) -> i64 {
        self.shares - self.filled - self.canceled
    }
    fn active(&self) -> bool {
        matches!(self.status, Status::Working | Status::PartiallyFilled)
    }
    fn start(&mut self, op: Operation, version: i64) -> Result<()> {
        if !self.active() || self.pending.is_some() {
            return Err(conflict("order cannot start another operation"));
        }
        self.pending = Some(Pending {
            operation: op,
            request_version: version,
            unknown: false,
        });
        Ok(())
    }
    fn report(&mut self, version: i64, outcome: Outcome) -> Result<()> {
        let pending = self
            .pending
            .as_mut()
            .filter(|p| p.request_version == version)
            .ok_or_else(|| conflict("no matching outstanding gateway request"))?;
        if outcome == Outcome::Unknown {
            if pending.unknown {
                return Err(conflict("outcome already unknown"));
            }
            pending.unknown = true;
            return Ok(());
        }
        match (pending.operation, outcome) {
            (Operation::Submit, Outcome::Accept) => self.status = Status::Working,
            (Operation::Submit, Outcome::Reject) => {
                self.status = Status::Rejected;
                self.canceled = self.shares;
            }
            (Operation::Cancel, Outcome::Accept) => {
                self.status = Status::Canceled;
                self.canceled = self.shares - self.filled;
            }
            (Operation::Replace { shares }, Outcome::Accept) => {
                if shares < self.filled {
                    return Err(conflict("replacement below executed quantity"));
                }
                self.shares = shares;
                if shares == self.filled {
                    self.status = Status::Filled;
                }
            }
            _ => {}
        }
        self.pending = None;
        Ok(())
    }
}
/// The same transition function validates writes, live deliveries and journal replay.
pub fn apply(
    previous: Option<OrderAggregate>,
    version: i64,
    change: &Change,
) -> Result<OrderAggregate> {
    let prior_version = previous.as_ref().map_or(0, |o| o.version);
    if prior_version.checked_add(1) != Some(version) {
        return Err(conflict("non-contiguous order version"));
    }
    if let Change::SubmitRequested {
        symbol,
        side,
        shares,
        ..
    } = change
    {
        if previous.is_some() {
            return Err(conflict("order already exists"));
        }
        if !quantity(*shares)
            || !(1..=12).contains(&symbol.len())
            || !symbol.bytes().all(|c| c.is_ascii_uppercase() || c == b'.')
            || !symbol.as_bytes()[0].is_ascii_uppercase()
        {
            return Err(Error::Invalid("invalid symbol or order quantity".into()));
        }
        return Ok(OrderAggregate {
            symbol: symbol.clone(),
            side: *side,
            shares: *shares,
            filled: 0,
            canceled: 0,
            status: Status::PendingSubmit,
            pending: Some(Pending {
                operation: Operation::Submit,
                request_version: version,
                unknown: false,
            }),
            version,
        });
    }
    let mut o = previous.ok_or_else(|| conflict("order does not exist"))?;
    match change {
        Change::CancelRequested { .. } => o.start(Operation::Cancel, version)?,
        Change::ReplaceRequested { shares, .. } => {
            if !quantity(*shares) || *shares <= o.filled {
                return Err(Error::Invalid(
                    "replacement must leave positive open quantity".into(),
                ));
            }
            o.start(Operation::Replace { shares: *shares }, version)?;
        }
        Change::Filled { fill } => {
            if !identifier(&fill.exec_id)
                || !quantity(fill.shares)
                || !(1..=MAX_CENTS).contains(&fill.price_cents)
                || !(0..=MAX_CENTS).contains(&fill.fee_cents)
            {
                return Err(Error::Invalid("invalid execution fields".into()));
            }
            if !o.active() || fill.shares > o.open_shares() {
                return Err(conflict(
                    "execution exceeds available shares or order is inactive",
                ));
            }
            o.filled += fill.shares;
            if o.filled == o.shares {
                o.status = Status::Filled;
                o.pending = None;
            } else {
                o.status = Status::PartiallyFilled;
            }
        }
        Change::GatewayReported {
            request_version,
            outcome,
        } => o.report(*request_version, *outcome)?,
        Change::SubmitRequested { .. } => unreachable!(),
    }
    o.version = version;
    Ok(o)
}
