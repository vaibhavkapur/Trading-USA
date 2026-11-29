use axum::{
    Router,
    body::{Body, to_bytes},
    http::{Method, Request, StatusCode},
};
use institutional_oms::{
    api::{App, Tokens},
    store::Store,
};
use serde_json::{Value, json};
use tower::ServiceExt;

const R: &str = "fixture-reader-token";
const T: &str = "fixture-trader-token";
const B: &str = "fixture-broker-token";
async fn call(
    router: &Router,
    method: Method,
    path: &str,
    key: &str,
    body: &Value,
) -> (StatusCode, Value) {
    let req = Request::builder()
        .method(method)
        .uri(path)
        .header("authorization", format!("Bearer {key}"))
        .header("content-type", "application/json")
        .body(Body::from(body.to_string()))
        .unwrap();
    let res = router.clone().oneshot(req).await.unwrap();
    let code = res.status();
    let bytes = to_bytes(res.into_body(), 1 << 20).await.unwrap();
    (code, serde_json::from_slice(&bytes).unwrap())
}
#[tokio::test]
async fn authorized_http_workflow_converges_and_exposes_lag_and_conflicts() {
    assert!(Tokens::new(T.into(), T.into(), B.into()).is_err());
    let app = App::new(
        Store::open(":memory:").unwrap(),
        Tokens::new(R.into(), T.into(), B.into()).unwrap(),
    );
    let router = app.router();
    let requests: Vec<Value> =
        serde_json::from_str(include_str!("../fixtures/commands.json")).unwrap();
    assert_eq!(
        call(&router, Method::GET, "/v1/state", "", &Value::Null)
            .await
            .0,
        401
    );
    for (r, role) in requests.iter().zip([T, B, T]) {
        for wrong in [R, if role == B { T } else { B }] {
            assert_eq!(
                call(&router, Method::POST, "/v1/commands", wrong, r)
                    .await
                    .0,
                403
            );
        }
        let (code, event) = call(&router, Method::POST, "/v1/commands", role, r).await;
        assert_eq!(code, 200);
        assert_eq!(
            call(&router, Method::POST, "/v1/commands", role, r).await.1,
            event
        );
        assert_eq!(
            call(&router, Method::GET, "/v1/metrics", R, &Value::Null)
                .await
                .1["pending_outbox"],
            1
        );
        while app.work_once().await.unwrap() {}
    }
    let (code, order) = call(&router, Method::GET, "/v1/orders/DEMO-1", R, &Value::Null).await;
    assert_eq!(
        (code, order["status"].as_str()),
        (StatusCode::OK, Some("canceled"))
    );
    let (_, book) = call(&router, Method::GET, "/v1/state", R, &Value::Null).await;
    assert_eq!(book["positions"]["XYZ"]["cash_cents"], -501040);
    let statement = serde_json::from_str(include_str!("../fixtures/statement.json")).unwrap();
    assert_eq!(
        call(&router, Method::POST, "/v1/reconcile", R, &statement)
            .await
            .1,
        json!([])
    );
    let mut stale = requests[2].clone();
    stale["client_key"] = json!("new");
    assert_eq!(
        call(&router, Method::POST, "/v1/commands", T, &stale)
            .await
            .0,
        409
    );
}
