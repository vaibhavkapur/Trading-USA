use criterion::Criterion;
use pre_trade_risk_engine::{
    domain::{Confirmation, ExecutionEvent, Reason},
    replay::{DEMO_TIME, fixture_store, simulated_order},
};
use std::time::{Duration, Instant};

/// Eight pairs per fresh fixture keep the 16-attempt rate policy unchanged.
fn sample(pairs: u64, mut observe: impl FnMut(Duration)) -> Duration {
    let mut elapsed = Duration::ZERO;
    let mut index = 0;
    while index < pairs {
        let store = fixture_store().unwrap();
        for _ in 0..8.min(pairs - index) {
            let accepted = simulated_order(format!("accepted-{index}"), 8);
            let overflow = simulated_order(format!("overflow-{index}"), 1);
            for order in [&accepted, &overflow] {
                let start = Instant::now();
                let d = store.submit(DEMO_TIME, order).unwrap();
                let delta = start.elapsed();
                if order.quantity == 8 {
                    assert!(d.allowed);
                } else {
                    assert_eq!(d.reason_codes, [Reason::NetExposure]);
                }
                observe(delta);
                elapsed += delta;
            }
            store
                .confirm(
                    DEMO_TIME,
                    &ExecutionEvent {
                        id: format!("cancel-{index}"),
                        order_id: accepted.id,
                        confirmation: Confirmation::Cancel,
                    },
                )
                .unwrap();
            index += 1;
        }
    }
    elapsed
}

fn main() {
    sample(500, |_| {});
    let mut ns = Vec::with_capacity(10000);
    sample(5000, |dt| ns.push(dt.as_nanos()));
    ns.sort_unstable();
    println!(
        "decisions={} p50_ns={} p95_ns={} p99_ns={}",
        ns.len(),
        ns[4999],
        ns[9499],
        ns[9899]
    );
    let mut criterion = Criterion::default()
        .without_plots()
        .sample_size(20)
        .warm_up_time(Duration::from_secs(1))
        .measurement_time(Duration::from_secs(2));
    criterion.bench_function("transactional decision pair (allow + reject)", |b| {
        b.iter_custom(|pairs| sample(pairs, |_| {}))
    });
    criterion.final_summary();
}
