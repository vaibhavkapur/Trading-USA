use crate::{
    domain::*,
    store::{Entry, Error, Result, Store},
};
use serde::{Deserialize, Serialize};
use std::sync::Arc;

/// Host-provisioned credentials. Tokens never enter command or audit serialization.
pub struct Controls {
    store: Arc<Store>,
    token: String,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(tag = "type", rename_all = "snake_case", deny_unknown_fields)]
pub enum Control {
    GlobalSwitch { active: bool },
    AccountSwitch { account: String, active: bool },
    ReplacePolicy { policy: RiskPolicy },
}

#[derive(PartialEq, Eq, Debug, Serialize, Deserialize)]
#[serde(rename_all = "SCREAMING_SNAKE_CASE")]
pub enum ControlStatus {
    Applied,
    Unauthorized,
    InvalidPolicy,
    VersionConflict,
    UnknownAccount,
    ClockRegression,
}

impl Controls {
    pub fn new(store: Arc<Store>, token: String) -> Result<Self> {
        if token.trim().is_empty() {
            return Err(Error::Invalid("missing operator credential"));
        }
        Ok(Self { store, token })
    }
    pub fn apply(
        &self,
        presented: Option<&str>,
        now: u64,
        command: &Control,
    ) -> Result<ControlStatus> {
        let authorized = presented == Some(self.token.as_str());
        self.store.transact(now, |_, ledger| {
            let status = if !authorized {
                ControlStatus::Unauthorized
            } else if now < ledger.last_ms {
                ControlStatus::ClockRegression
            } else {
                apply(ledger, command)
            };
            if status == ControlStatus::Applied {
                ledger.last_ms = now;
            }
            let entry = Entry {
                kind: "control".into(),
                actor: if authorized {
                    "risk_operator"
                } else {
                    "unauthenticated"
                }
                .into(),
                object_id: String::new(),
                account: match command {
                    Control::AccountSwitch { account, .. } => account.clone(),
                    _ => String::new(),
                },
                input: serde_json::to_value(command)?,
                result: serde_json::to_value(&status)?,
            };
            Ok((status, entry))
        })
    }
}

fn apply(l: &mut Ledger, command: &Control) -> ControlStatus {
    match command {
        Control::GlobalSwitch { active } => l.switches.global = *active,
        Control::AccountSwitch { account, active } => {
            if !l.snapshot.accounts.contains_key(account) {
                return ControlStatus::UnknownAccount;
            }
            if *active {
                l.switches.accounts.insert(account.clone());
            } else {
                l.switches.accounts.remove(account);
            }
        }
        Control::ReplacePolicy { policy } => {
            if !policy.valid() {
                return ControlStatus::InvalidPolicy;
            }
            if l.policy.version.checked_add(1) != Some(policy.version) {
                return ControlStatus::VersionConflict;
            }
            l.policy = policy.clone();
        }
    }
    ControlStatus::Applied
}
