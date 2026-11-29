use institutional_oms::{
    domain::*,
    store::{Boundary, Store},
};
use serde::Serialize;
use std::{env, io};

fn print(value: impl Serialize) -> Result<()> {
    serde_json::to_writer_pretty(io::stdout().lock(), &value)?;
    println!();
    Ok(())
}
fn run() -> Result<()> {
    let args: Vec<_> = env::args().skip(1).collect();
    let [path, op, rest @ ..] = args.as_slice() else {
        return Err(Error::Invalid(
            "usage: institutional-oms DB OPERATION [ARG]".into(),
        ));
    };
    let mut db = Store::open(path)?;
    match (op.as_str(), rest) {
        ("command", []) => print(db.command(&serde_json::from_reader(io::stdin().lock())?)?),
        ("order", [id]) => print(db.order(id)?),
        ("serve", []) => {
            let port = env::var("OMS_PORT")
                .unwrap_or_else(|_| "8080".into())
                .parse()
                .map_err(|_| Error::Invalid("OMS_PORT must be a TCP port".into()))?;
            tokio::runtime::Runtime::new()?.block_on(institutional_oms::api::serve(db, port))
        }
        ("metrics", []) => print(db.metrics()?),
        ("worker", []) => db.drain(),
        ("state", []) => print(db.state()?),
        ("replay", []) => print(db.replay()?),
        ("snapshot", []) => print(db.snapshot()?),
        ("rebuild", []) => print(db.rebuild(true)?),
        ("rebuild", [flag]) if flag == "--full" => print(db.rebuild(false)?),
        ("reconcile", []) => {
            let statement = serde_json::from_reader(io::stdin().lock())?;
            let breaks = db.state()?.reconcile(&statement)?;
            print(&breaks)?;
            if !breaks.is_empty() {
                std::process::exit(2);
            }
            Ok(())
        }
        ("worker", [flag]) if flag == "--crash-after-apply" || flag == "--crash-after-publish" => {
            let stop = if flag == "--crash-after-apply" {
                Boundary::Applied
            } else {
                Boundary::Published
            };
            let inject_crash = |boundary| {
                if boundary == stop {
                    let message = serde_json::json!({
                        "level": "error",
                        "event": "injected_crash",
                        "boundary": format!("{boundary:?}")
                    });
                    eprintln!("{message}");
                    std::process::exit(75);
                }
                Ok(())
            };
            while db.tick(inject_crash)? {}
            Ok(())
        }
        _ => Err(Error::Invalid("unknown operation or arguments".into())),
    }
}
fn main() {
    if let Err(err) = run() {
        eprintln!(
            "{}",
            serde_json::json!({"level":"error","error":err.to_string()})
        );
        std::process::exit(1);
    }
}
