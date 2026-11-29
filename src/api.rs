use crate::{
    domain::{Error, OrderAggregate, OrderCommand, OrderEvent, Request, Result},
    metrics::Metrics,
    projection::{Book, ReconciliationBreak, Statement},
    store::Store,
};
use axum::{
    Extension, Json, Router,
    extract::{Path, State},
    http::{StatusCode, header::AUTHORIZATION},
    middleware::{self, Next},
    response::{IntoResponse, Response},
    routing::{get, post},
};
use std::{
    env,
    net::{Ipv4Addr, SocketAddrV4},
    sync::{Arc, Mutex},
    time::Duration,
};

#[derive(Clone, Copy, PartialEq)]
enum Role {
    Reader,
    Trader,
    Broker,
}
pub struct Tokens {
    keys: [(Role, String); 3],
}
impl Tokens {
    pub fn new(reader: String, trader: String, broker: String) -> Result<Self> {
        let keys = [
            (Role::Reader, reader),
            (Role::Trader, trader),
            (Role::Broker, broker),
        ];
        for (i, (_, key)) in keys.iter().enumerate() {
            if key.len() < 16
                || !key.bytes().all(|b| b.is_ascii_graphic())
                || keys[..i].iter().any(|(_, k)| k == key)
            {
                return Err(Error::Invalid("three distinct bearer tokens of at least 16 visible ASCII characters are required".into()));
            }
        }
        Ok(Self { keys })
    }
    fn from_env() -> Result<Self> {
        let read = |k| {
            env::var(k).map_err(|_| Error::Invalid(format!("missing environment variable {k}")))
        };
        Self::new(
            read("OMS_READER_TOKEN")?,
            read("OMS_TRADER_TOKEN")?,
            read("OMS_BROKER_TOKEN")?,
        )
    }
}
#[derive(Clone)]
pub struct App {
    db: Arc<Mutex<Store>>,
    tokens: Arc<Tokens>,
}
impl App {
    pub fn new(db: Store, tokens: Tokens) -> Self {
        Self {
            db: Arc::new(Mutex::new(db)),
            tokens: Arc::new(tokens),
        }
    }
    async fn database<T, F>(&self, f: F) -> Result<T>
    where
        T: Send + 'static,
        F: FnOnce(&mut Store) -> Result<T> + Send + 'static,
    {
        let db = self.db.clone();
        tokio::task::spawn_blocking(move || {
            let mut guard = db
                .lock()
                .map_err(|_| Error::Corrupt("database worker lock poisoned".into()))?;
            f(&mut guard)
        })
        .await
        .map_err(|e| Error::Corrupt(e.to_string()))?
    }
    pub async fn work_once(&self) -> Result<bool> {
        self.database(|db| db.tick(|_| Ok(()))).await
    }
    pub fn router(&self) -> Router {
        Router::new()
            .route("/v1/commands", post(command))
            .route("/v1/orders/{id}", get(order))
            .route("/v1/state", get(state))
            .route("/v1/metrics", get(metrics))
            .route("/v1/reconcile", post(reconcile))
            .layer(middleware::from_fn_with_state(self.clone(), authenticate))
            .with_state(self.clone())
    }
}
fn failure(code: StatusCode, message: &str) -> Response {
    (code, Json(serde_json::json!({"error":message}))).into_response()
}
impl IntoResponse for Error {
    fn into_response(self) -> Response {
        match self {
            Error::Invalid(_) => failure(StatusCode::UNPROCESSABLE_ENTITY, &self.to_string()),
            Error::Conflict(_) => failure(StatusCode::CONFLICT, &self.to_string()),
            e => {
                eprintln!(
                    "{}",
                    serde_json::json!({"level":"error","event":"request_failed","error":e.to_string()})
                );
                failure(
                    StatusCode::INTERNAL_SERVER_ERROR,
                    "internal error; inspect service logs",
                )
            }
        }
    }
}
async fn authenticate(
    State(app): State<App>,
    mut req: axum::extract::Request,
    next: Next,
) -> Response {
    let token = req
        .headers()
        .get(AUTHORIZATION)
        .and_then(|v| v.to_str().ok())
        .and_then(|s| s.strip_prefix("Bearer "));
    let Some((role, _)) = app
        .tokens
        .keys
        .iter()
        .find(|(_, k)| Some(k.as_str()) == token)
    else {
        return failure(StatusCode::UNAUTHORIZED, "valid bearer token required");
    };
    req.extensions_mut().insert(*role);
    next.run(req).await
}
async fn command(
    State(app): State<App>,
    Extension(role): Extension<Role>,
    Json(req): Json<Request>,
) -> Response {
    let permitted = match req.command {
        OrderCommand::Fill { .. } | OrderCommand::Resolve { .. } => Role::Broker,
        _ => Role::Trader,
    };
    if role != permitted {
        return failure(StatusCode::FORBIDDEN, "role cannot issue this command");
    }
    let result: Result<OrderEvent> = app.database(move |db| db.command(&req)).await;
    match result {
        Ok(event) => {
            eprintln!(
                "{}",
                serde_json::json!({"level":"info","event":"command_receipt","order_id":event.order_id,"event_id":event.event_id,"version":event.version})
            );
            Json(event).into_response()
        }
        Err(e) => e.into_response(),
    }
}
async fn order(State(app): State<App>, Path(id): Path<String>) -> Response {
    let result: Result<Option<OrderAggregate>> = app.database(move |db| db.order(&id)).await;
    match result {
        Ok(Some(o)) => Json(o).into_response(),
        Ok(None) => failure(StatusCode::NOT_FOUND, "order not projected"),
        Err(e) => e.into_response(),
    }
}
async fn state(State(app): State<App>) -> Result<Json<Book>> {
    app.database(Store::state).await.map(Json)
}
async fn metrics(State(app): State<App>) -> Result<Json<Metrics>> {
    app.database(|db| db.metrics()).await.map(Json)
}
async fn reconcile(
    State(app): State<App>,
    Json(s): Json<Statement>,
) -> Result<Json<Vec<ReconciliationBreak>>> {
    app.database(move |db| db.state()?.reconcile(&s))
        .await
        .map(Json)
}
pub async fn serve(db: Store, port: u16) -> Result<()> {
    let app = App::new(db, Tokens::from_env()?);
    let listener =
        tokio::net::TcpListener::bind(SocketAddrV4::new(Ipv4Addr::LOCALHOST, port)).await?;
    eprintln!(
        "{}",
        serde_json::json!({"level":"info","event":"listening","address":listener.local_addr()?.to_string()})
    );
    let worker = app.clone();
    let task = tokio::spawn(async move {
        loop {
            match worker.work_once().await {
                Ok(true) => continue,
                Ok(false) => tokio::time::sleep(Duration::from_millis(25)).await,
                Err(e) => {
                    eprintln!(
                        "{}",
                        serde_json::json!({"level":"error","event":"worker_retry","error":e.to_string()})
                    );
                    tokio::time::sleep(Duration::from_secs(1)).await;
                }
            }
        }
    });
    let result = axum::serve(listener, app.router()).await;
    task.abort();
    Ok(result?)
}
