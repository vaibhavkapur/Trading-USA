use smart_order_routing_engine::{domain::*, input};
const CFG: &str = include_str!("../config/venues.sor");
const DEMO: &str = include_str!("../fixtures/demo.sor");

#[test]
fn three_venues_and_finite_liquidity() {
    let cfg = input::config(CFG).unwrap();
    assert_eq!(cfg.venues.len(), 3);
    let tape = input::scenario(DEMO, &cfg).unwrap();
    let Update::Quote(mut q) = tape.events[0].update else {
        panic!()
    };
    assert_eq!(q.take(Side::Buy, 2000), 550);
    assert_eq!(q.take(Side::Buy, 1), 0);
    assert_eq!(q.touch(Side::Sell).1, 500);
}
#[test]
fn bad_contracts_fail_closed() {
    let cfg = input::config(CFG).unwrap();
    for bad in [
        DEMO.replace("SCENARIO 1", "SCENARIO 2"),
        DEMO.replace("quote 0 ALPHA", "quote 0 UNKNOWN"),
        DEMO.replace("buy 1000", "buy -1"),
        DEMO.replace("999900", "1000001"),
        DEMO.replace("quote 0 ALPHA", "quote 2 ALPHA"),
    ] {
        assert!(input::scenario(&bad, &cfg).is_err());
    }
    assert!(input::config(&format!("{CFG}\nvenue ALPHA 0 1 1 1 0")).is_err());
}
