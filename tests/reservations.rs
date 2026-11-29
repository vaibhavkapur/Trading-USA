use pre_trade_risk_engine::{domain::*, store::Store};
use std::sync::{Arc, Barrier};
use tempfile::tempdir;
const T: u64 = 1764599400000;
fn setup() -> (RiskPolicy, ExposureSnapshot) {
    (
        serde_json::from_str(include_str!("../config/policy.json")).unwrap(),
        serde_json::from_str(include_str!("../fixtures/snapshot.json")).unwrap(),
    )
}
fn order(id: &str, quantity: u32) -> OrderIntent {
    OrderIntent {
        id: id.into(),
        account: "PAPER".into(),
        symbol: "ALFA".into(),
        side: Side::Buy,
        quantity,
        limit_cents: Cents(10000),
    }
}
fn event(id: &str, confirmation: Confirmation) -> ExecutionEvent {
    ExecutionEvent {
        id: id.into(),
        order_id: "a".into(),
        confirmation,
    }
}
#[test]
fn racing_connections_share_the_same_limit() {
    let dir = tempdir().unwrap();
    let path = dir.path().join("risk.sqlite");
    let (p, s) = setup();
    let store = Store::create(&path, p, s).unwrap();
    let barrier = Arc::new(Barrier::new(16));
    let handles = (0..16)
        .map(|i| {
            let store = Store::open(&path).unwrap();
            let barrier = barrier.clone();
            std::thread::spawn(move || {
                barrier.wait();
                store.submit(T, &order(&i.to_string(), 1)).unwrap()
            })
        })
        .collect::<Vec<_>>();
    let decisions: Vec<_> = handles.into_iter().map(|h| h.join().unwrap()).collect();
    assert_eq!(decisions.iter().filter(|d| d.allowed).count(), 8);
    assert!(
        decisions
            .iter()
            .filter(|d| !d.allowed)
            .all(|d| d.reason_codes == [Reason::NetExposure])
    );
    assert_eq!(store.ledger().unwrap().reservations.len(), 8);
    assert_eq!(store.audit().unwrap().len(), 16);
}
#[test]
fn fills_survive_release_and_retry() {
    let (p, s) = setup();
    let store = Store::memory(p, s).unwrap();
    assert!(store.submit(T, &order("a", 8)).unwrap().allowed);
    let fill = event("e1", Confirmation::Fill { quantity: 3 });
    assert_eq!(store.confirm(T, &fill).unwrap(), EventStatus::Applied);
    assert_eq!(store.confirm(T, &fill).unwrap(), EventStatus::Duplicate);
    assert!(!store.submit(T, &order("b", 1)).unwrap().allowed);
    assert_eq!(
        store
            .confirm(T, &event("e2", Confirmation::Cancel))
            .unwrap(),
        EventStatus::Applied
    );
    assert!(store.submit(T, &order("c", 5)).unwrap().allowed);
    let ledger = store.ledger().unwrap();
    assert_eq!(ledger.snapshot.accounts["PAPER"].positions["ALFA"], 3);
    assert_eq!(ledger.reservations.len(), 1);
    assert!(
        store
            .submit(T, &order("a", 1))
            .unwrap()
            .reason_codes
            .contains(&Reason::DuplicateOrder)
    );
}
#[test]
fn conflicting_or_excess_fills_latch_the_gate() {
    for evt in [
        event("e1", Confirmation::Cancel),
        event("e2", Confirmation::Fill { quantity: 8 }),
    ] {
        let (p, s) = setup();
        let store = Store::memory(p, s).unwrap();
        store.submit(T, &order("a", 8)).unwrap();
        store
            .confirm(T, &event("e1", Confirmation::Fill { quantity: 2 }))
            .unwrap();
        assert_eq!(store.confirm(T, &evt).unwrap(), EventStatus::Inconsistent);
        let ledger = store.ledger().unwrap();
        assert_eq!(ledger.reservations["a"].remaining, 6);
        assert_eq!(ledger.snapshot.accounts["PAPER"].positions["ALFA"], 2);
        assert!(
            store
                .submit(T, &order("b", 1))
                .unwrap()
                .reason_codes
                .contains(&Reason::StateInconsistent)
        );
    }
}
#[test]
fn failed_audit_write_rolls_back_and_reopen_recovers() {
    let dir = tempdir().unwrap();
    let path = dir.path().join("risk.sqlite");
    let (p, s) = setup();
    let store = Store::create(&path, p, s).unwrap();
    let conn = rusqlite::Connection::open(&path).unwrap();
    conn.execute_batch("CREATE TRIGGER fail BEFORE UPDATE ON ledger BEGIN SELECT RAISE(ABORT,'injected outage'); END").unwrap();
    assert!(store.submit(T, &order("a", 8)).is_err());
    assert!(store.audit().unwrap().is_empty() && store.ledger().unwrap().reservations.is_empty());
    conn.execute_batch("DROP TRIGGER fail").unwrap();
    assert!(store.submit(T, &order("a", 8)).unwrap().allowed);
    let reopened = Store::open(&path).unwrap();
    assert!(!reopened.submit(T, &order("b", 1)).unwrap().allowed);
    assert!(
        Store::read_only(&path)
            .unwrap()
            .submit(T, &order("c", 1))
            .is_err()
    );
}
#[test]
fn missing_price_for_existing_position_fails_closed() {
    let (p, mut s) = setup();
    s.quotes.remove("BETA");
    let store = Store::memory(p, s).unwrap();
    let mut o = order("a", 1);
    o.account = "HEDGE".into();
    assert_eq!(
        store.submit(T, &o).unwrap().reason_codes,
        [Reason::MissingQuote]
    );
}
