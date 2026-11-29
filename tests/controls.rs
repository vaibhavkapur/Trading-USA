use pre_trade_risk_engine::{control::*, domain::*, store::Store};
use std::sync::Arc;
const T: u64 = 1764599400000;

#[test]
fn auth_scope_revision_and_audit() {
    let mut policy: RiskPolicy =
        serde_json::from_str(include_str!("../config/policy.json")).unwrap();
    let store = Arc::new(
        Store::memory(
            policy.clone(),
            serde_json::from_str(include_str!("../fixtures/snapshot.json")).unwrap(),
        )
        .unwrap(),
    );
    let capability = "test capability";
    let controls = Controls::new(store.clone(), capability.into()).unwrap();
    let token = Some(capability);
    let halt = Control::GlobalSwitch { active: true };
    assert_eq!(
        controls.apply(None, T + 1000, &halt).unwrap(),
        ControlStatus::Unauthorized
    );
    let kill = Control::AccountSwitch {
        account: "PAPER".into(),
        active: true,
    };
    assert_eq!(
        controls.apply(token, T, &kill).unwrap(),
        ControlStatus::Applied
    );
    assert!(!store.ledger().unwrap().switches.global);
    assert_eq!(
        store
            .ledger()
            .unwrap()
            .switches
            .accounts
            .iter()
            .collect::<Vec<_>>(),
        ["PAPER"]
    );
    assert_eq!(
        controls
            .apply(
                token,
                T,
                &Control::ReplacePolicy {
                    policy: policy.clone()
                }
            )
            .unwrap(),
        ControlStatus::VersionConflict
    );
    policy.version = 2;
    policy.max_quantity = 0;
    assert_eq!(
        controls
            .apply(
                token,
                T,
                &Control::ReplacePolicy {
                    policy: policy.clone()
                }
            )
            .unwrap(),
        ControlStatus::InvalidPolicy
    );
    policy.max_quantity = 2;
    assert_eq!(
        controls
            .apply(token, T, &Control::ReplacePolicy { policy })
            .unwrap(),
        ControlStatus::Applied
    );
    assert_eq!(
        controls.apply(token, T - 1, &halt).unwrap(),
        ControlStatus::ClockRegression
    );
    assert_eq!(
        controls.apply(token, T, &halt).unwrap(),
        ControlStatus::Applied
    );
    let audit = store.audit().unwrap();
    assert_eq!(audit.len(), 8);
    assert_eq!(audit[1].actor, "unauthenticated");
    assert_eq!(audit.last().unwrap().policy_version, 2);
    assert!(
        !serde_json::to_string(&audit)
            .unwrap()
            .contains("test capability")
    );
}
