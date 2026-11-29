use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap, BTreeSet};

/// Signed integer USD cents. Configuration and wire fields name the unit.
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord, Serialize, Deserialize)]
#[serde(transparent)]
pub struct Cents(pub i64);

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct RiskPolicy {
    pub version: u32,
    pub max_quantity: u32,
    pub max_order_cents: Cents,
    pub max_gross_cents: Cents,
    pub max_net_cents: Cents,
    pub collar_bps: u32,
    pub max_age_ms: u64,
    pub rate_window_ms: u64,
    pub max_orders_in_window: u32,
    pub restricted_symbols: BTreeSet<String>,
}

pub fn valid_id(s: &str) -> bool {
    (1..=64).contains(&s.len())
        && s.bytes()
            .all(|c| c.is_ascii_alphanumeric() || b"._-".contains(&c))
}

pub fn valid_symbol(s: &str) -> bool {
    (1..=12).contains(&s.len())
        && s.bytes().all(|c| c.is_ascii_uppercase() || c == b'.')
        && s.as_bytes()[0].is_ascii_uppercase()
        && !s.ends_with('.')
        && !s.contains("..")
}

impl RiskPolicy {
    pub fn valid(&self) -> bool {
        self.version > 0
            && self.max_quantity > 0
            && self.max_order_cents.0 > 0
            && self.max_gross_cents.0 > 0
            && self.max_net_cents.0 > 0
            && self.collar_bps <= 10_000
            && self.max_age_ms > 0
            && self.rate_window_ms > 0
            && (1..=100_000).contains(&self.max_orders_in_window)
            && self.restricted_symbols.iter().all(|s| valid_symbol(s))
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Side {
    Buy,
    Sell,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct OrderIntent {
    pub id: String,
    pub account: String,
    pub symbol: String,
    pub side: Side,
    pub quantity: u32,
    pub limit_cents: Cents,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Quote {
    pub mark_cents: Cents,
    pub as_of_ms: u64,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct AccountSnapshot {
    pub as_of_ms: u64,
    pub positions: BTreeMap<String, i64>,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct ExposureSnapshot {
    pub accounts: BTreeMap<String, AccountSnapshot>,
    pub quotes: BTreeMap<String, Quote>,
}

impl ExposureSnapshot {
    pub fn valid(&self) -> bool {
        !self.accounts.is_empty()
            && self.accounts.iter().all(|(name, acct)| {
                valid_id(name) && acct.positions.keys().all(|s| valid_symbol(s))
            })
            && self
                .quotes
                .iter()
                .all(|(s, q)| valid_symbol(s) && q.mark_cents.0 > 0)
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Reservation {
    pub order: OrderIntent,
    pub remaining: u32,
}

#[derive(Clone, Debug, Default, Serialize, Deserialize)]
pub struct KillSwitchState {
    pub global: bool,
    pub accounts: BTreeSet<String>,
}

#[derive(Debug, Copy, Clone, PartialEq, Eq, Serialize, Deserialize, PartialOrd, Ord)]
#[serde(rename_all = "SCREAMING_SNAKE_CASE")]
pub enum Reason {
    InvalidOrder,
    UnknownAccount,
    DuplicateOrder,
    StateInconsistent,
    ClockRegression,
    GlobalKill,
    AccountKill,
    RestrictedSymbol,
    MissingQuote,
    StaleData,
    FutureData,
    MaxQuantity,
    MaxOrderNotional,
    PriceCollar,
    GrossExposure,
    NetExposure,
    OrderRate,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct RiskDecision {
    pub schema_version: u32,
    pub order_id: String,
    pub account: String,
    pub policy_version: u32,
    pub at_ms: u64,
    pub allowed: bool,
    pub reason_codes: Vec<Reason>,
    /// Decimal integer strings keep wide projections lossless for JSON clients.
    pub projected_gross_cents: Option<String>,
    pub projected_abs_net_cents: Option<String>,
}

#[derive(Clone, Serialize, Deserialize)]
pub struct Ledger {
    pub policy: RiskPolicy,
    pub snapshot: ExposureSnapshot,
    pub reservations: BTreeMap<String, Reservation>,
    pub switches: KillSwitchState,
    pub inconsistent: bool,
    pub last_ms: u64,
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn symbols_and_scope_are_canonical() {
        assert!(valid_symbol("BRK.B") && valid_id("paper-01"));
        for bad in ["", "msft", "A..B", ".A", "A.", "A/B"] {
            assert!(!valid_symbol(bad));
        }
    }
    #[test]
    fn rejects_invalid_policy_at_load() {
        let mut p: RiskPolicy =
            serde_json::from_str(include_str!("../config/policy.json")).unwrap();
        assert!(p.valid());
        p.max_gross_cents = Cents(0);
        assert!(!p.valid());
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "type", rename_all = "snake_case", deny_unknown_fields)]
pub enum Confirmation {
    Fill { quantity: u32 },
    Cancel,
    Reject,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct ExecutionEvent {
    pub id: String,
    pub order_id: String,
    pub confirmation: Confirmation,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum EventStatus {
    Applied,
    Duplicate,
    Inconsistent,
}
