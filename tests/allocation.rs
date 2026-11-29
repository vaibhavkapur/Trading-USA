use smart_order_routing_engine::{domain::*, input, router::*};

#[test]
fn rankings_sizes_and_limits_work_on_both_sides() {
    let cfg = input::config(include_str!("../config/venues.sor")).unwrap();
    let mut s = input::scenario(include_str!("../fixtures/demo.sor"), &cfg).unwrap();
    let mut b = book(&cfg);
    for e in s.events {
        if let Update::Quote(q) = e.update {
            b.get_mut(&e.venue).unwrap().quote = Some(q);
        }
    }
    for side in [Side::Buy, Side::Sell] {
        s.parent.side = side;
        s.parent.limit = if side == Side::Buy { 1000000 } else { 999900 };
        for (policy, first, total) in [
            (Strategy::Cost, "CHARLIE", 1000),
            (Strategy::Price, "ALPHA", 1000),
            (
                Strategy::Single("BRAVO".into()),
                "BRAVO",
                if side == Side::Buy { 400 } else { 450 },
            ),
        ] {
            let decisions = allocate(&b, &s.parent, &policy, 1000, 0, cfg.max_age);
            let selected: Vec<_> = decisions.iter().filter(|d| d.quantity > 0).collect();
            assert_eq!(selected[0].venue, first);
            assert_eq!(selected.iter().map(|d| d.quantity).sum::<i64>(), total);
        }
        s.parent.limit -= side.sign();
        assert!(
            allocate(&b, &s.parent, &Strategy::Cost, 1000, 0, cfg.max_age)
                .iter()
                .all(|d| d.reason == "parent_limit")
        );
    }
}
