use pre_trade_risk_engine::{
    domain::{Ledger, OrderIntent},
    evaluate::snapshot_decision,
};
use serde::Deserialize;
use std::io;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Request {
    schema_version: u8,
    ledger: Ledger,
    order: OrderIntent,
    now_ms: u64,
    attempts: u64,
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let request: Request = serde_json::from_reader(io::stdin().lock())?;
    if request.schema_version != 1 {
        return Err("unsupported risk snapshot version".into());
    }
    let decide = || {
        snapshot_decision(
            &request.ledger,
            &request.order,
            request.now_ms,
            request.attempts,
        )
    };
    match std::env::args().skip(1).collect::<Vec<_>>().as_slice() {
        [] => serde_json::to_writer(io::stdout().lock(), &decide()?)?,
        [arg] if arg == "--benchmark" => {
            for _ in 0..100 {
                std::hint::black_box(decide()?);
            }
            let mut samples = Vec::with_capacity(10_000);
            for _ in 0..10_000 {
                let start = std::time::Instant::now();
                std::hint::black_box(decide()?);
                samples.push(start.elapsed().as_nanos() as u64);
            }
            samples.sort_unstable();
            serde_json::to_writer(
                io::stdout().lock(),
                &serde_json::json!({
                    "samples": samples.len(), "warmup": 100, "p50_ns": samples[4999],
                    "p95_ns": samples[9499], "p99_ns": samples[9899]
                }),
            )?;
        }
        _ => return Err("usage: risk-snapshot [--benchmark]".into()),
    }
    Ok(())
}
