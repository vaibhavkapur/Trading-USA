use pre_trade_risk_engine::{
    dashboard,
    replay::{self, AppResult},
    store::Store,
};
use std::{path::Path, sync::Arc};

#[tokio::main]
async fn main() {
    if let Err(error) = dispatch().await {
        eprintln!(
            "{}",
            serde_json::json!({"schema_version":1,"event":"command_failed","error":error.to_string()})
        );
        std::process::exit(1);
    }
}
async fn dispatch() -> AppResult<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    match args.first().map(String::as_str) {
        Some("replay") if (2..=3).contains(&args.len()) => {
            for line in replay::run(Path::new(&args[1]), args.get(2).map(Path::new))?.lines {
                println!("{line}");
            }
        }
        Some("burst") if args.len() == 1 => println!("{}", replay::burst()?),
        Some("serve") if (2..=3).contains(&args.len()) => {
            let store = Store::read_only(Path::new(&args[1]))?;
            let port = args
                .get(2)
                .map(|s| s.parse::<u16>())
                .transpose()?
                .unwrap_or(8080);
            let listener = tokio::net::TcpListener::bind(("127.0.0.1", port)).await?;
            eprintln!("Decision review at http://{}", listener.local_addr()?);
            axum::serve(listener, dashboard::router(Arc::new(store))).await?;
        }
        _ => {
            return Err(
                "usage: pre-trade-risk-engine replay SCENARIO [NEW_DB] | burst | serve DB [PORT]"
                    .into(),
            );
        }
    }
    Ok(())
}
