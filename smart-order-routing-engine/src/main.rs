use smart_order_routing_engine::{input, router::Strategy, simulation};
use std::{
    env, fs,
    io::{self, Write},
    process::ExitCode,
};

fn run() -> Result<(), String> {
    let args: Vec<_> = env::args().skip(1).collect();
    let [config, scenario, strategy] = args.as_slice() else {
        return Err("usage: sor CONFIG SCENARIO price|cost|single:VENUE".into());
    };
    let read = |path: &String| fs::read_to_string(path).map_err(|e| format!("{path}: {e}"));
    let cfg = input::config(&read(config)?).map_err(|e| format!("{config}: {e}"))?;
    let tape = input::scenario(&read(scenario)?, &cfg).map_err(|e| format!("{scenario}: {e}"))?;
    let policy = Strategy::parse(strategy, &cfg)?;
    let mut out = io::BufWriter::new(io::stdout().lock());
    simulation::run(&cfg, &tape, &policy, &mut out)
        .and_then(|_| out.flush())
        .map_err(|e| e.to_string())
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
