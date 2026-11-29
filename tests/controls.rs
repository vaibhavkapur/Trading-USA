use smart_order_routing_engine::{input, router::Strategy, simulation::run};
fn trace(side: &str, age: i64, policy: Strategy, events: &str) -> String {
    let cfg = input::config(&format!(
        "SOR_CONFIG 1\ncontrols {age} 12\nvenue A 30 2 1 100 1\nvenue B -30 2 1 100 0"
    ))
    .unwrap();
    let limit = if side == "buy" { 200 } else { 1 };
    let tape = input::scenario(
        &format!(
            "SOR_SCENARIO 1\nmeta test 9 0 synthetic\nparent X {side} 100 {limit} 15\n{events}"
        ),
        &cfg,
    )
    .unwrap();
    let mut log = vec![];
    run(&cfg, &tape, &policy, &mut log).unwrap();
    String::from_utf8(log).unwrap()
}
#[test]
fn better_protected_price_blocks_routing_and_execution() {
    for side in ["buy", "sell"] {
        let initial = "quote 0 A 99 100 101 100\nquote 0 B 98 100 102 100";
        let log = trace(side, 20, Strategy::Cost, initial);
        assert!(log.contains("\"reason\":\"better_protected_quote\""));
        assert!(log.contains("\"event\":\"fill\",\"venue\":\"A\""));
        let changed = "quote 0 B 98 100 102 100\nquote 1 A 99 100 101 100";
        let log = trace(side, 20, Strategy::Cost, changed);
        assert!(
            log.lines()
                .any(|l| l.contains("\"reject\"") && l.contains("better_protected_quote"))
        );
        assert!(!log.contains("\"event\":\"fill\",\"venue\":\"B\""));
    }
}
#[test]
fn expiry_unblocks_fresh_venue_and_rechecks_on_arrival() {
    let log = trace(
        "buy",
        4,
        Strategy::Single("B".into()),
        "quote 0 A 98 100 100 100\nquote 3 B 98 100 101 100",
    );
    assert!(log.contains("\"utc_ms\":5,\"event\":\"submit\",\"venue\":\"B\""));
    assert!(log.contains("\"utc_ms\":7,\"event\":\"fill\""));
    let log = trace("buy", 1, Strategy::Cost, "quote 0 A 99 100 101 100");
    assert!(
        log.lines()
            .any(|l| l.contains("\"reject\"") && l.contains("stale_quote"))
    );
    assert!(!log.contains("\"event\":\"fill\""));
}
#[test]
fn outage_rejects_in_flight_child_and_recovery_requires_new_snapshot() {
    let log = trace(
        "buy",
        20,
        Strategy::Price,
        "quote 0 A 90 100 100 100\nstatus 1 A down\nquote 2 A 90 100 100 100\nstatus 3 A up\nquote 5 A 90 20 100 20",
    );
    assert!(
        log.lines()
            .any(|l| l.contains("\"reject\"") && l.contains("venue_down"))
    );
    assert!(!log.contains("\"utc_ms\":3,\"event\":\"submit\""));
    assert!(log.contains("\"filled\":20,\"unfilled\":80"));
}
