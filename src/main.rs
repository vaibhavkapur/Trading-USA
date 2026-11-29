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
        ("worker", []) => db.drain(),
        ("worker", [flag]) if flag == "--crash-after-apply" || flag == "--crash-after-publish" => {
            let stop = if flag == "--crash-after-apply" {
                Boundary::Applied
            } else {
                Boundary::Published
            };
            while db.tick(|b|{
                if b==stop {
                    eprintln!("{}",serde_json::json!({"level":"error","event":"injected_crash","boundary":format!("{b:?}")}));
                    std::process::exit(75);
                }
                Ok(())
            })? {}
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
