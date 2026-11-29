//! Read-only views of a committed audit snapshot.
use crate::{
    domain::{Reason, RiskDecision},
    store::{AuditRecord, Store},
};
use axum::{Json, Router, extract::State, http::StatusCode, response::Html, routing::get};
use std::{collections::BTreeMap, fmt::Write, sync::Arc};

type HttpError = (StatusCode, &'static str);
type Db = State<Arc<Store>>;

async fn records(store: Arc<Store>) -> Result<Vec<AuditRecord>, HttpError> {
    tokio::task::spawn_blocking(move || store.audit())
        .await
        .map_err(|_| (StatusCode::SERVICE_UNAVAILABLE, "Audit worker unavailable"))?
        .map_err(|err| {
            eprintln!(
                "{}",
                serde_json::json!({"event":"audit_read_failed","error":err.to_string()})
            );
            (StatusCode::SERVICE_UNAVAILABLE, "Audit store unavailable")
        })
}
pub fn router(store: Arc<Store>) -> Router {
    Router::new()
        .route("/", get(dashboard))
        .route("/api/v1/audit", get(audit))
        .route("/metrics", get(metrics))
        .with_state(store)
}
async fn audit(State(store): Db) -> Result<Json<Vec<AuditRecord>>, HttpError> {
    Ok(Json(records(store).await?))
}

struct Summary {
    allowed: usize,
    rejected: usize,
    reasons: BTreeMap<Reason, usize>,
    decisions: Vec<(usize, RiskDecision)>,
}

fn summarize(rows: &[AuditRecord]) -> Result<Summary, HttpError> {
    let mut summary = Summary {
        allowed: 0,
        rejected: 0,
        reasons: BTreeMap::new(),
        decisions: vec![],
    };
    for (i, row) in rows.iter().enumerate().filter(|(_, r)| r.kind == "order") {
        let d: RiskDecision = serde_json::from_value(row.result.clone()).map_err(|_| {
            (
                StatusCode::INTERNAL_SERVER_ERROR,
                "Unreadable decision contract",
            )
        })?;
        if d.allowed {
            summary.allowed += 1;
        } else {
            summary.rejected += 1;
        }
        for reason in &d.reason_codes {
            *summary.reasons.entry(*reason).or_default() += 1;
        }
        summary.decisions.push((i, d));
    }
    Ok(summary)
}

fn code(reason: Reason) -> String {
    serde_json::to_value(reason)
        .expect("unit enum")
        .as_str()
        .expect("reason name")
        .into()
}
fn explanation(reason: Reason) -> &'static str {
    match reason {
        Reason::InvalidOrder => "Invalid identifier, symbol, quantity or limit price.",
        Reason::UnknownAccount => "Account is outside the snapshot scope.",
        Reason::DuplicateOrder => "This order identifier has already been submitted.",
        Reason::StateInconsistent => "Ledger or execution history requires reconciliation.",
        Reason::ClockRegression => "Event time precedes the gate watermark.",
        Reason::GlobalKill => "Operator suspended all accounts.",
        Reason::AccountKill => "Operator suspended this account.",
        Reason::RestrictedSymbol => "Instrument appears on the restricted list.",
        Reason::MissingQuote => "A required instrument mark is missing.",
        Reason::StaleData => "The age of a required mark or account snapshot exceeds policy.",
        Reason::FutureData => "A required snapshot is dated after the decision.",
        Reason::MaxQuantity => "Proposed shares exceed the order limit.",
        Reason::MaxOrderNotional => "Quantity times limit price exceeds the order limit.",
        Reason::PriceCollar => "Limit price falls outside the permitted band around the mark.",
        Reason::GrossExposure => "Worst-case total absolute exposure exceeds the account limit.",
        Reason::NetExposure => "Worst-case absolute net exposure exceeds the account limit.",
        Reason::OrderRate => "Account has exhausted the rolling order window.",
    }
}
async fn metrics(State(store): Db) -> Result<String, HttpError> {
    let s = summarize(&records(store).await?)?;
    let mut out = format!(
        "# TYPE risk_decisions_total counter\nrisk_decisions_total{{outcome=\"allow\"}} {}\nrisk_decisions_total{{outcome=\"reject\"}} {}\n# TYPE risk_rejection_reasons_total counter\n",
        s.allowed, s.rejected
    );
    for (reason, count) in s.reasons {
        writeln!(
            out,
            "risk_rejection_reasons_total{{reason=\"{}\"}} {count}",
            code(reason)
        )
        .unwrap();
    }
    Ok(out)
}
fn escape(text: &str) -> String {
    text.replace('&', "&amp;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
        .replace('"', "&quot;")
        .replace('\'', "&#39;")
}
async fn dashboard(State(store): Db) -> Result<Html<String>, HttpError> {
    let rows = records(store).await?;
    let s = summarize(&rows)?;
    let mut html = String::from(include_str!("dashboard.html"));
    write!(html,"<section class='stats' aria-label='Decision totals'><div>Orders<strong>{}</strong></div><div>Allowed<strong>{}</strong></div><div>Rejected<strong class='rust'>{}</strong></div></section>",s.decisions.len(),s.allowed,s.rejected).unwrap();
    html.push_str("<main><aside><h2>Rejection reasons</h2><ul>");
    let mut ranked: Vec<_> = s.reasons.iter().collect();
    ranked.sort_by_key(|(r, n)| (std::cmp::Reverse(**n), **r));
    for (&reason, count) in ranked {
        write!(html, "<li><span>{}</span><b>{count}</b></li>", code(reason)).unwrap();
    }
    if s.rejected == 0 {
        html.push_str("<li>No rejections recorded</li>");
    }
    html.push_str("</ul></aside><section><h2>Decisions</h2>");
    let mut policies = BTreeMap::new();
    for row in &rows {
        if row.kind == "initialize"
            || (row.kind == "control"
                && row.result == "APPLIED"
                && row.input["type"] == "replace_policy")
        {
            policies.insert(row.policy_version, &row.input["policy"]);
        }
    }
    for (i, d) in s.decisions.iter().rev() {
        let row = &rows[*i];
        let (class, outcome) = if d.allowed {
            ("allow", "Allow")
        } else {
            ("reject", "Reject")
        };
        write!(html,"<details><summary><span class='{class}'>{outcome}</span><b>{}</b><span>{} · v{}</span></summary>",escape(&d.order_id),escape(&d.account),d.policy_version).unwrap();
        for reason in &d.reason_codes {
            write!(
                html,
                "<p><code>{}</code> {}</p>",
                code(*reason),
                explanation(*reason)
            )
            .unwrap();
        }
        let evidence = serde_json::json!({"at_utc_ms":d.at_ms,"order":row.input,"projected_gross_cents":d.projected_gross_cents,"projected_abs_net_cents":d.projected_abs_net_cents,"policy":policies.get(&d.policy_version)});
        write!(
            html,
            "<pre>{}</pre></details>",
            escape(&serde_json::to_string_pretty(&evidence).unwrap())
        )
        .unwrap();
    }
    if s.decisions.is_empty() {
        html.push_str("<p>No orders recorded.</p>");
    }
    html.push_str("</section></main></body></html>");
    Ok(Html(html))
}
