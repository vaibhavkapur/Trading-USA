use smart_order_routing_engine::input;
use std::{env, fs, process::ExitCode};

fn run() -> Result<(), String> {
    let args: Vec<_> = env::args().skip(1).collect();
    let [config, scenario] = args.as_slice() else {
        return Err("usage: sor CONFIG SCENARIO".into());
    };
    let read = |path: &String| fs::read_to_string(path).map_err(|e| format!("{path}: {e}"));
    let cfg = input::config(&read(config)?)?;
    let scenario = input::scenario(&read(scenario)?, &cfg)?;
    println!(
        "{}: {} shares across {} venues",
        scenario.name,
        scenario.parent.quantity,
        cfg.venues.len()
    );
    Ok(())
}
fn main() -> ExitCode {
    match run() {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("sor: {e}");
            ExitCode::FAILURE
        }
    }
}
