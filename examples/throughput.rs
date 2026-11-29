//! Serial, end-to-end local benchmark of the same store and worker as the service.
use institutional_oms::{
    domain::{Error, OrderCommand, Request, Result},
    store::Store,
};
use std::{env, time::Instant};

fn main() -> Result<()> {
    let count: usize = env::args()
        .nth(1)
        .unwrap_or_else(|| "250".into())
        .parse()
        .map_err(|_| Error::Invalid("expected a positive number of orders".into()))?;
    if !(1..=1_000_000).contains(&count) {
        return Err(Error::Invalid("order count outside 1..=1000000".into()));
    }
    let temp = tempfile::tempdir()?;
    let mut store = Store::open(temp.path().join("benchmark.sqlite"))?;
    let fixture: Vec<Request> = serde_json::from_str(include_str!("../fixtures/commands.json"))?;
    let start = Instant::now();
    for i in 0..count {
        for template in &fixture {
            let mut request = template.clone();
            request.client_key = format!("{}-{i}", request.client_key);
            request.order_id = format!("order-{i}");
            if let OrderCommand::Fill { fill } = &mut request.command {
                fill.exec_id = format!("execution-{i}");
            }
            store.command(&request)?;
            store.drain()?;
        }
    }
    let seconds = start.elapsed().as_secs_f64();
    let metrics = store.metrics()?;
    if metrics.applied_events != 5 * count as i64
        || metrics.pending_deliveries != 0
        || store.state()? != store.replay()?
    {
        return Err(Error::Corrupt("benchmark completeness check failed".into()));
    }
    println!(
        "{}",
        serde_json::json!({"orders":count,"client_commands":3*count,"projected_events":metrics.applied_events,
        "seconds":seconds,"events_per_second":metrics.applied_events as f64/seconds,"commands_per_second":(3*count) as f64/seconds})
    );
    Ok(())
}
