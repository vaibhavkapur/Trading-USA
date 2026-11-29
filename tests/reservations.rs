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
    assert_eq!(store.audit().unwrap().len(), 17);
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
    assert!(store.audit().unwrap().len() == 1 && store.ledger().unwrap().reservations.is_empty());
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

proptest::proptest! {
    #![proptest_config(proptest::test_runner::Config::with_cases(48))]
    // Compare approval with brute-force execution of every subset of resting orders.
    #[test]
    fn independent_fill_outcomes_bound_both_limits(
        first_position in -4..=4i64, second_position in -4..=4i64,
        orders in proptest::collection::vec((proptest::bool::ANY,proptest::bool::ANY,1..=4u32),1..=6)
    ) {
        let (p,mut snapshot)=setup();
        let start=[first_position*10000,second_position*5000];
        snapshot.accounts.get_mut("PAPER").unwrap().positions =
            [("ALFA".into(),first_position),("BETA".into(),second_position)].into();
        let store=Store::memory(p,snapshot).unwrap();
        let mut resting=Vec::new();
        for (i,(beta,sell,qty)) in orders.into_iter().enumerate() {
            let mut intent=order(&i.to_string(),qty);
            let instrument=usize::from(beta);
            if beta {intent.symbol="BETA".into();intent.limit_cents=Cents(5000);}
            if sell {intent.side=Side::Sell;}
            let signed=if sell {-1}else{1}*i64::from(qty)*intent.limit_cents.0;
            resting.push((instrument,signed));
            let mut gross=0; let mut net=0;
            for outcome in 0..(1<<resting.len()) {
                let mut values=start;
                for (bit,&(s,change)) in resting.iter().enumerate() {
                    if outcome&(1<<bit)!=0 {values[s]+=change;}
                }
                gross=gross.max(values[0].abs()+values[1].abs());
                net=net.max((values[0]+values[1]).abs());
            }
            let d=store.submit(T,&intent).unwrap();
            proptest::prop_assert_eq!(d.allowed,gross<=100000 && net<=80000);
            proptest::prop_assert_eq!(d.projected_gross_cents,Some(gross.to_string()));
            proptest::prop_assert_eq!(d.projected_abs_net_cents,Some(net.to_string()));
            if !d.allowed {resting.pop();}
        }
    }
}

#[test]
fn unusable_store_and_invalid_initial_policy_never_approve() {
    let dir = tempdir().unwrap();
    let path = dir.path().join("risk.sqlite");
    assert!(Store::open(&path).is_err());
    let (mut p, s) = setup();
    p.max_net_cents = Cents(0);
    assert!(Store::memory(p, s).is_err());
    let (p, s) = setup();
    let store = Store::create(&path, p, s).unwrap();
    let db = rusqlite::Connection::open(&path).unwrap();
    db.execute("UPDATE ledger SET document='{}'", []).unwrap();
    assert!(store.submit(T, &order("a", 1)).is_err());
    assert_eq!(store.audit().unwrap().len(), 1);
}

proptest::proptest! {
    #![proptest_config(proptest::test_runner::Config::with_cases(24))]
    #[test]
    fn concurrent_grants_never_oversubscribe(quantities in proptest::collection::vec(1..=8u32,2..=8)) {
        let (policy,snapshot)=setup();
        let store=Arc::new(Store::memory(policy,snapshot).unwrap());
        let barrier=Arc::new(Barrier::new(quantities.len()));
        let workers:Vec<_>=quantities.into_iter().enumerate().map(|(i,qty)|{
            let store=store.clone();let barrier=barrier.clone();
            std::thread::spawn(move||{barrier.wait();(qty,store.submit(T,&order(&i.to_string(),qty)).unwrap())})
        }).collect();
        let mut filled_capacity=0;
        let mut refused=Vec::new();
        for worker in workers {
            let (qty,decision)=worker.join().unwrap();
            if decision.allowed {filled_capacity+=qty;} else {refused.push(qty);}
        }
        proptest::prop_assert!(filled_capacity<=8);
        proptest::prop_assert!(refused.into_iter().all(|qty|qty+filled_capacity>8));
        proptest::prop_assert_eq!(filled_capacity,store.ledger().unwrap().reservations.values().map(|r|r.remaining).sum::<u32>());
    }
}
