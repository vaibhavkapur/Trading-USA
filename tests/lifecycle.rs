use smart_order_routing_engine::{domain::*, input, router::Strategy, simulation::*};
fn replay(travel: i64, cancel: i64, events: &str) -> (RouteMetrics, String) {
    let cfg = input::config(&format!(
        "SOR_CONFIG 1\ncontrols 20 3\nvenue A 1 {travel} {cancel} 1000 1"
    ))
    .unwrap();
    let tape = input::scenario(&format!("SOR_SCENARIO 1\nmeta test 1 0 synthetic\nparent TEST buy 100 120 8\nquote 0 A 90 100 100 100\n{events}"),&cfg).unwrap();
    let mut log = vec![];
    let m = run(&cfg, &tape, &Strategy::Cost, &mut log).unwrap();
    (m, String::from_utf8(log).unwrap())
}
#[test]
fn delayed_cancel_keeps_shares_reserved() {
    let (m, log) = replay(4, 2, "");
    assert_eq!((m.filled, m.children), (100, 1));
    assert!(log.contains("\"cancel_pending\":true"));
    let (m, log) = replay(6, 2, "");
    assert_eq!(m.filled, 0);
    assert!(log.contains("\"event\":\"cancel_ack\""));
}
#[test]
fn executable_size_can_shrink_and_limits_follow_the_submitted_child() {
    let (m, log) = replay(2, 1, "quote 1 A 90 50 99 35");
    assert_eq!((m.filled, m.notional, m.fees), (35, 3465, 35));
    assert_eq!(m.cost_x2(Side::Buy), Some(350));
    assert!(log.contains("\"event\":\"ioc_cancel\""));
    let (_, log) = replay(2, 1, "quote 1 A 90 50 110 100");
    assert!(log.contains("\"reason\":\"child_limit\""));
}

#[test]
fn deadline_drains_children_and_acknowledgment_wins_arrival_tie() {
    let cfg = input::config("SOR_CONFIG 1\ncontrols 20 20\nvenue A 0 5 2 100 1").unwrap();
    for (deadline, expected_filled) in [(3, 0), (4, 100)] {
        let text = format!(
            "SOR_SCENARIO 1\nmeta race 1 0 synthetic\nparent T buy 100 100 {deadline}\nquote 0 A 99 100 100 100"
        );
        let tape = input::scenario(&text, &cfg).unwrap();
        let mut log = vec![];
        let metrics = run(&cfg, &tape, &Strategy::Price, &mut log).unwrap();
        let log = String::from_utf8(log).unwrap();
        assert_eq!(metrics.filled, expected_filled);
        assert_eq!(metrics.children, 1);
        assert!(log.contains("\"reason\":\"deadline\""));
        assert!(log.contains("\"utc_ms\":5,\"event\":\"metrics\""));
    }
}
