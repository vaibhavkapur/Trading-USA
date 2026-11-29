use axum::{
    body::{Body, to_bytes},
    http::{Method, Request, StatusCode},
};
use pre_trade_risk_engine::{dashboard, replay, store::Store};
use std::{path::Path, sync::Arc};
use tempfile::tempdir;
use tower::ServiceExt;

#[tokio::test]
async fn read_only_http_views_explain_committed_rejections() {
    let dir = tempdir().unwrap();
    let path = dir.path().join("session.sqlite");
    replay::run(Path::new("fixtures/session.json"), Some(&path)).unwrap();
    let app = dashboard::router(Arc::new(Store::read_only(&path).unwrap()));
    for (route, needle) in [
        ("/", "Worst-case absolute net exposure"),
        ("/metrics", "risk_decisions_total{outcome=\"allow\"} 7"),
        ("/api/v1/audit", "order_gateway"),
    ] {
        let response = app
            .clone()
            .oneshot(Request::builder().uri(route).body(Body::empty()).unwrap())
            .await
            .unwrap();
        assert_eq!(response.status(), StatusCode::OK);
        let bytes = to_bytes(response.into_body(), 1_000_000).await.unwrap();
        assert!(std::str::from_utf8(&bytes).unwrap().contains(needle));
    }
    let response = app
        .oneshot(
            Request::builder()
                .method(Method::POST)
                .uri("/api/v1/audit")
                .body(Body::empty())
                .unwrap(),
        )
        .await
        .unwrap();
    assert_eq!(response.status(), StatusCode::METHOD_NOT_ALLOWED);
}
