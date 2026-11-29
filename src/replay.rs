use crate::{
    control::{Control, Controls},
    domain::*,
    store::{Error, Store},
};
use serde::{Deserialize, Serialize, de::DeserializeOwned};
use std::{
    error::Error as StdError,
    fs::File,
    path::{Path, PathBuf},
    sync::{Arc, Barrier},
};
pub type AppResult<T> = Result<T, Box<dyn StdError + Send + Sync>>;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Scenario {
    schema_version: u32,
    pub provenance: String,
    pub seed: u64,
    policy_file: PathBuf,
    snapshot_file: PathBuf,
    events: Vec<Timed>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Timed {
    at_ms: u64,
    action: Action,
}

#[derive(Deserialize)]
#[serde(tag = "type", rename_all = "snake_case", deny_unknown_fields)]
enum Action {
    Order { order: OrderIntent },
    Execution { event: ExecutionEvent },
    Control { channel: Channel, command: Control },
}
#[derive(Deserialize)]
#[serde(rename_all = "snake_case")]
enum Channel {
    Operator,
    Guest,
}

pub fn load_json<T: DeserializeOwned>(path: &Path) -> AppResult<T> {
    let file = File::open(path).map_err(|e| format!("{}: {e}", path.display()))?;
    serde_json::from_reader(file).map_err(|e| format!("{}: {e}", path.display()).into())
}

pub struct Replay {
    pub store: Arc<Store>,
    pub lines: Vec<String>,
}

fn label<T: Serialize>(value: &T) -> AppResult<String> {
    let raw = serde_json::to_value(value)?;
    Ok(raw
        .as_str()
        .ok_or(Error::Invalid("expected a serialized status"))?
        .into())
}

// Isolated fixture actors exercise the same authorization path as a host-provisioned operator.
const FIXTURE_CAPABILITY: &str = "synthetic replay operator";

pub fn run(path: &Path, new_db: Option<&Path>) -> AppResult<Replay> {
    let scenario: Scenario = load_json(path)?;
    if scenario.schema_version != 1 || scenario.provenance.trim().is_empty() {
        return Err("unsupported replay schema or missing provenance".into());
    }
    let base = path.parent().unwrap_or(Path::new("."));
    let policy = load_json(&base.join(scenario.policy_file))?;
    let snapshot = load_json(&base.join(scenario.snapshot_file))?;
    let store = Arc::new(match new_db {
        Some(path) => Store::create(path, policy, snapshot)?,
        None => Store::memory(policy, snapshot)?,
    });
    let controls = Controls::new(store.clone(), FIXTURE_CAPABILITY.into())?;
    let mut lines = Vec::new();
    for Timed { at_ms, action } in scenario.events {
        let line = match action {
            Action::Order { order } => {
                let decision = store.submit(at_ms, &order)?;
                let outcome = if decision.allowed {
                    "ALLOW".into()
                } else {
                    let reasons = decision
                        .reason_codes
                        .iter()
                        .map(label)
                        .collect::<AppResult<Vec<_>>>()?;
                    format!("REJECT {}", reasons.join(","))
                };
                format!("order {} v{} {outcome}", order.id, decision.policy_version)
            }
            Action::Execution { event } => format!(
                "execution {} {}",
                event.id,
                label(&store.confirm(at_ms, &event)?)?
            ),
            Action::Control { channel, command } => {
                let presented = match channel {
                    Channel::Operator => Some(FIXTURE_CAPABILITY),
                    Channel::Guest => None,
                };
                format!(
                    "control {}",
                    label(&controls.apply(presented, at_ms, &command)?)?
                )
            }
        };
        lines.push(line);
    }
    Ok(Replay { store, lines })
}

pub fn fixture_store() -> crate::store::Result<Store> {
    Store::memory(
        serde_json::from_str(include_str!("../config/policy.json"))?,
        serde_json::from_str(include_str!("../fixtures/snapshot.json"))?,
    )
}

pub const DEMO_TIME: u64 = 1764599400000;
pub fn simulated_order(id: String, quantity: u32) -> OrderIntent {
    OrderIntent {
        id,
        account: "PAPER".into(),
        symbol: "ALFA".into(),
        side: Side::Buy,
        quantity,
        limit_cents: Cents(10000),
    }
}

pub fn burst() -> AppResult<String> {
    let store = Arc::new(fixture_store()?);
    let barrier = Arc::new(Barrier::new(16));
    let handles = (0..16)
        .map(|i| {
            let store = store.clone();
            let barrier = barrier.clone();
            std::thread::spawn(move || {
                let order = simulated_order(format!("burst-{i}"), 1);
                barrier.wait();
                store.submit(DEMO_TIME, &order)
            })
        })
        .collect::<Vec<_>>();
    let mut allowed = 0;
    for h in handles {
        let d = h
            .join()
            .map_err(|_| Error::Invalid("burst worker failed"))??;
        if d.allowed {
            allowed += 1;
        } else if d.reason_codes != [Reason::NetExposure] {
            return Err("unexpected burst rejection".into());
        }
    }
    let controls = Controls::new(store.clone(), FIXTURE_CAPABILITY.into())?;
    controls.apply(
        Some(FIXTURE_CAPABILITY),
        DEMO_TIME,
        &Control::GlobalSwitch { active: true },
    )?;
    let mut probe = simulated_order("post-switch".into(), 1);
    probe.account = "HEDGE".into();
    let halt = store.submit(DEMO_TIME, &probe)?;
    let remaining: u32 = store
        .ledger()?
        .reservations
        .values()
        .map(|r| r.remaining)
        .sum();
    if (allowed, remaining) != (8, 8) || halt.reason_codes != [Reason::GlobalKill] {
        return Err("burst invariant failed".into());
    }
    Ok(format!(
        "burst workers=16 allowed={allowed} rejected={} reserved_shares={remaining}\npost-switch HEDGE REJECT GLOBAL_KILL",
        16 - allowed
    ))
}
