"use strict";
const groups = {
  Workspace: [
    ["Overview", "▦"],
    ["Research lab", "⌁"],
    ["Trading terminal", "⇄"],
    ["Portfolio", "◫"],
  ],
  Execution: [
    ["Order monitor", "☷"],
    ["Risk controls", "◇"],
    ["Market replay", "≋"],
    ["Cost analysis", "∑"],
  ],
  Intelligence: [
    ["Financial intelligence", "▤"],
    ["Multi-asset lab", "◈"],
    ["Operations", "⊞"],
  ],
};
const titles = {
  Overview: "Desk overview",
  Portfolio: "Portfolio allocations",
  "Order monitor": "Execution monitor",
  Operations: "Desk operations",
};
const el = (id) => document.getElementById(id);
const esc = (v) =>
  String(v ?? "—").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const money = (c) =>
  c == null
    ? "—"
    : (c / 100).toLocaleString("en-US", { style: "currency", currency: "USD" });
const time = (ms) => new Date(ms).toISOString().slice(11, 19) + " UTC";
const pill = (s, t = "") => `<span class="pill ${t}">${esc(s)}</span>`;
const pretty = (o) =>
  `<details><summary>Inspect record</summary><pre>${esc(JSON.stringify(o, null, 2))}</pre></details>`;
const row = (a, b, c = "") =>
  `<div class="listrow"><div><b>${esc(a)}</b><small>${esc(c)}</small></div><div class="value">${b}</div></div>`;
const card = (title, body, sub = "", right = "") =>
  `<section class="card"><div class="cardhead"><div><h2>${esc(title)}</h2><div class="sub">${esc(sub)}</div></div>${right}</div>${body}</section>`;
const table = (heads, rows, empty = "No records in this session.") =>
  rows.length
    ? `<div class="scroll"><table><thead><tr>${heads.map((s) => `<th>${esc(s)}</th>`).join("")}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`
    : `<p class="empty">${esc(empty)}</p>`;
const metric = (label, value, detail) =>
  `<div class="metric"><div class="overline">${esc(label)}</div><strong>${esc(value)}</strong><span class="meta">${esc(detail)}</span></div>`;
const btn = (label, act, id = "", disabled = false, style = "") =>
  `<button class="${style}" data-action="${esc(act)}" data-id="${esc(id)}" ${disabled ? "disabled" : ""}>${esc(label)}</button>`;
let section = "Overview",
  view = "session",
  state,
  registry = [],
  audit = [],
  token = "",
  tab = "Options",
  generation = 0,
  locked = false;
const cache = new Map();
const interactive = () => view === "session";
const navButton = (s) => btn("Open " + s, "nav", s, false, "small");
async function api(path, options = {}) {
  const res = await fetch("/api/v1" + path, options);
  const body = await res.json();
  if (!res.ok) throw Error(body.message || body.error || "Request failed");
  return body;
}
async function post(path, data) {
  if (!interactive())
    throw Error("Choose Interactive session to issue a command.");
  if (!token) {
    el("access").showModal();
    throw Error("Enter the token for this action, then retry.");
  }
  // Keep the key on transport failure so a retry recovers the original command.
  const signature = JSON.stringify([path, data]);
  const key = sessionStorage.getItem(signature) || crypto.randomUUID();
  sessionStorage.setItem(signature, key);
  const result = await api(path, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: "Bearer " + token,
      "Idempotency-Key": key,
    },
    body: JSON.stringify(data),
  });
  sessionStorage.removeItem(signature);
  return result;
}
async function component(name) {
  if (!cache.has(name)) {
    const info = registry.find((r) => r.component === name);
    if (info?.check?.status !== "verified") return null;
    cache.set(name, await api("/integrations/" + name));
  }
  return cache.get(name);
}
function chart(points) {
  if (!points?.length)
    return '<p class="empty">Run the fixture experiment to see held-out equity.</p>';
  const width = 640,
    height = 216,
    l = 62,
    r = 10,
    t = 15,
    b = 24;
  const values = points.map((p) => p.cents);
  let low = Math.min(...values),
    high = Math.max(...values);
  const pad = Math.max((high - low) * 0.14, 1);
  low -= pad;
  high += pad;
  const x = (i) => l + ((width - l - r) * i) / Math.max(points.length - 1, 1);
  const y = (v) => t + ((height - t - b) * (high - v)) / (high - low);
  const line = points
    .map(
      (p, i) => (i ? "L" : "M") + x(i).toFixed(2) + " " + y(p.cents).toFixed(2),
    )
    .join(" ");
  const ticks = [0, 1, 2, 3].map((i) => {
    const v = low + ((high - low) * i) / 3;
    return `<line x1="${l}" x2="${width - r}" y1="${y(v)}" y2="${y(v)}" stroke="#dce6e6" stroke-dasharray="3 4"/><text x="${l - 7}" y="${y(v) + 3}" text-anchor="end">${(v / 100).toLocaleString("en-US", { maximumFractionDigits: 0 })}</text>`;
  });
  return `<svg class="chart" viewBox="0 0 ${width} ${height}" role="img" aria-label="Held-out simulated equity, ${esc(points[0].date)} to ${esc(points.at(-1).date)}"><defs><linearGradient id="shade" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#53ac97" stop-opacity=".3"/><stop offset="1" stop-color="#53ac97" stop-opacity=".02"/></linearGradient></defs>${ticks.join("")}<path d="${line} L${width - r} ${height - b} L${l} ${height - b} Z" fill="url(#shade)"/><path d="${line}" fill="none" stroke="#168273" stroke-width="2.5" stroke-linejoin="round"/><circle cx="${x(points.length - 1)}" cy="${y(values.at(-1))}" r="4" fill="#168273"/></svg><div class="chartlabels"><span>${esc(points[0].date)}</span><span>${esc(points.at(-1).date)}</span></div>`;
}
const snapQuote = (s) => state.quote.find((q) => q.symbol === s);
const mark = (q) => (q.bid_cents + q.ask_cents) / 2;
const nav = () =>
  state.account.cash_cents +
  Object.entries(state.account.positions).reduce(
    (a, [s, n]) => a + n * mark(snapQuote(s)),
    0,
  );
function watch() {
  return table(
    ["Symbol", "Bid", "Ask", "Feed"],
    state.quote.map((q) => [
      `<b class="symbol">${esc(q.symbol)}</b>`,
      money(q.bid_cents),
      money(q.ask_cents),
      fresh(q) ? pill("Fresh") : pill("Stale", "warn"),
    ]),
  );
}
const fresh = (q) =>
  q.valid && state.session.now_ms - q.at_ms <= state.session.policy.max_age_ms;
function orders() {
  return table(
    ["Symbol", "Side", "Filled / Qty", "Limit", "Status"],
    state.order
      .slice()
      .reverse()
      .map((o) => [
        `<b class="symbol">${esc(o.symbol)}</b>`,
        esc(o.side),
        o.filled + " / " + o.quantity,
        money(o.limit_cents),
        pill(
          o.state,
          o.state === "FILLED"
            ? ""
            : o.state === "RISK_REJECTED"
              ? "bad"
              : "warn",
        ),
      ]),
  );
}
function overview() {
  const run = state.run.at(-1),
    acc = state.account,
    verified = registry.filter((r) => r.check?.status === "verified").length;
  const stats =
    metric(
      "Portfolio NAV",
      money(state.valuation.nav_cents),
      "Cash + marked equity",
    ) +
    metric(
      "Available cash",
      money(state.valuation.available_cash_cents),
      "After reservations • USD",
    ) +
    metric(
      "Execution cost",
      money(
        state.tca.some((t) => t.cost_x2_cents === null)
          ? null
          : state.tca.reduce((a, t) => a + t.cost_x2_cents / 2, 0),
      ),
      "Arrival slippage + fees",
    ) +
    metric(
      "Reconciliation",
      state.reconciliation.status === "matched" ? "Matched" : "Hold",
      state.fill.length + " unique fills",
    );
  const figure = card(
    "Holdout equity",
    `<div class="legend"><i class="line"></i>${esc(run?.strategy || "Fixture strategy")} · USD</div>${chart(run?.equity)}`,
    run
      ? run.pair.join(" / ") + "  ·  chronological pairs experiment"
      : "Chronological pairs experiment",
    pill("Research replay"),
  );
  const systems = card(
    "Desk status",
    row(
      "Risk switch",
      pill(
        state.session.kill ? "Halted" : "Armed",
        state.session.kill ? "bad" : "",
      ),
      "Dispatch control",
    ) +
      row(
        "Market data",
        pill(state.quote.every(fresh) ? "Fresh" : "Degraded"),
        "Synthetic equities feed",
      ) +
      row(
        "Integrations",
        `<b>${verified} / ${registry.length}</b>`,
        "Local verification runs",
      ) +
      row("Journal", pill("Matched"), "Replay and projection"),
  );
  return `<div class="stats">${stats}</div><div class="grid"><div>${figure}${card("Parent orders", orders(), "Approved simulation mandates", navButton("Order monitor"))}</div><div>${systems}${card("Market watch", watch(), "USD · synthetic quotes")}</div></div>`;
}
function portfolio() {
  const a = state.account;
  return (
    card(
      "Account balances",
      new Array(
        metric("Cash", money(a.cash_cents), "USD"),
        metric(
          "Realized P&L",
          money(state.valuation.realized_cents),
          "Average cost",
        ),
        metric(
          "Unrealized P&L",
          money(state.valuation.unrealized_cents),
          state.valuation.quality + " marks",
        ),
        metric(
          "Portfolio NAV",
          money(state.valuation.nav_cents),
          "Midpoint valuation",
        ),
      )
        .join("")
        .replace(/^/, '<div class="stats">') + "</div>",
      "SIM-USD",
    ) +
    card(
      "Equity positions",
      table(
        ["Symbol", "Shares", "Mid", "Market value", "Weight"],
        Object.entries(a.positions).map(([s, n]) => [
          esc(s),
          n,
          money(mark(snapQuote(s))),
          money(n * mark(snapQuote(s))),
          ((100 * n * mark(snapQuote(s))) / nav()).toFixed(2) + "%",
        ]),
      ),
    ) +
    (state.run.length
      ? card(
          "Allocation target",
          pretty(state.run.at(-1).allocation),
          "Long-only overlay on the research pair",
        )
      : "")
  );
}
function research() {
  const run = state.run.at(-1);
  return (
    card(
      "Research ticket",
      `<textarea id="prompt" aria-label="Research request">Evaluate the fixture equity pair and propose a simulated allocation.</textarea><div class="actions">${btn("Run experiment", "research", "", !interactive(), "primary")}</div>${table(
        ["Ticket", "State"],
        state.ticket
          .slice(-4)
          .map((t) => [
            esc(t.id),
            esc(t.status) + (t.error ? " · " + esc(t.error) : ""),
          ]),
      )}`,
      "Deterministic fixture agent",
    ) +
    (run
      ? card(
          run.pair.join(" / ") + " holdout",
          `<div class="stats">${metric("Net P&L", money(run.holdout.net_pnl_cents), "After costs")}${metric("Drawdown", money(run.holdout.max_drawdown_cents), "Peak to trough")}${metric("Fees", money(run.holdout.fees_cents), "Holdout")}${metric("Sessions", run.equity.length, "Final evaluation")}</div>${chart(run.equity)}<p>${esc(run.limitations)}</p>${pretty(run.manifest)}<div class="actions">${btn("Create allocation proposal", "from-run", run.id, !interactive() || !run.orders.length, "primary")}</div>`,
        ) +
        card(
          "Tool trace",
          table(
            ["Role", "Tool", "Evidence hash"],
            run.trace.map((t) => [
              esc(t.role),
              esc(t.tool),
              esc(t.reference.slice(0, 16)),
            ]),
          ),
        )
      : "")
  );
}
function trading() {
  const q = state.quote[0];
  const ticket = card(
    "Limit order ticket",
    `<form class="form" id="ticket"><label>Symbol<select name="symbol">${state.quote.map((q) => `<option>${esc(q.symbol)}</option>`).join("")}</select></label><label>Side<select name="side"><option>buy</option><option>sell</option></select></label><label>Shares<input name="quantity" type="number" min="1" value="15" required></label><label>Limit (cents)<input name="limit" type="number" min="1" value="${q.ask_cents}" required></label><label>Schedule<select name="algorithm"><option>TWAP</option><option>VWAP</option><option>POV</option></select></label><button class="primary" ${!interactive() ? "disabled" : ""}>Create proposal</button></form>`,
    "Proposer role · SIM-USD",
  );
  const proposals = state.proposal
    .slice()
    .reverse()
    .map((p) => {
      const a = state.approval.find((a) => a.id === p.id);
      const stale =
        state.session.now_ms >= p.expires_ms ||
        p.orders.some((o) => !fresh(snapQuote(o.symbol)));
      return card(
        "Proposal " + p.id.slice(0, 8),
        table(
          ["Symbol", "Side", "Quantity", "Limit", "Algo"],
          p.orders.map((o) => [
            esc(o.symbol),
            esc(o.side),
            o.quantity,
            money(o.limit_cents),
            esc(o.algorithm),
          ]),
        ) +
          `<div class="code">SHA-256 ${esc(p.proposal_hash)}</div><div class="actions">${btn("Approve exact proposal", "approve", p.id, !interactive() || stale || !!a)}${btn("Reserve orders", "submit", p.id, !interactive() || !a || a.used || stale, "primary")}</div>`,
        "Expires " + time(p.expires_ms) + " · policy v" + p.policy_version,
        pill(
          stale
            ? "Stale / expired"
            : a?.used
              ? "Consumed"
              : a
                ? "Approved"
                : "Awaiting review",
          stale ? "bad" : a ? "" : "warn",
        ),
      );
    });
  return ticket + card("Market watch", watch()) + proposals.join("");
}
function execution() {
  return (
    card("Parent orders", orders()) +
    state.order
      .slice()
      .reverse()
      .map((o) => {
        const active = [
          "RESERVED",
          "PARTIALLY_FILLED",
          "DISPATCH_PENDING",
          "UNKNOWN",
          "CANCEL_PENDING",
        ].includes(o.state);
        return card(
          o.symbol + " · " + o.algorithm,
          `<div class="code">${esc(o.id)}</div><div class="actions">${btn("Execute next slice", "step", o.id, !interactive() || !active || o.cancel_requested || o.state === "UNKNOWN", "primary")}${btn("Request cancel", "cancel", o.id, !interactive() || !active || o.cancel_requested)}${btn("Confirm cancel", "confirm_cancel", o.id, !interactive() || !o.cancel_requested || !active)}${btn("Reconcile receipt", "recover", o.id, !interactive() || !o.child)} </div>${table(
            ["Slot", "Venue", "Shares", "Price", "State"],
            state.child
              .filter((c) => c.order_id === o.id)
              .map((c) => [
                c.slot + 1,
                esc(c.venue),
                c.quantity,
                money(c.price_cents),
                esc(c.state),
              ]),
          )}${pretty({ risk: o.decision, children: state.child.filter((c) => c.order_id === o.id) })}`,
          o.filled + " of " + o.quantity + " shares",
          pill(o.state),
        );
      })
      .join("")
  );
}
function risk() {
  const p = state.session.policy;
  return (
    card(
      "Pre-trade controls",
      `<div class="stats">${metric("Order cap", money(p.max_order_cents), "Per parent")}${metric("Gross cap", money(p.max_gross_cents), "Includes reservations")}${metric("Maximum shares", p.max_quantity, "Per order")}${metric("Price collar", p.collar_bps + " bp", "From mark")}</div><div class="actions">${btn(state.session.kill ? "Reset kill switch" : "Activate kill switch", "switch", "", !interactive())}${btn("Advance clock 31s", "advance", "", !interactive())}${btn("Restore fixture quotes", "refreshQuotes", "", !interactive())}</div>`,
      "Policy v" + p.version + " · operator role",
      pill(state.session.kill ? "Halted" : "Armed"),
    ) +
    card(
      "Risk decisions",
      table(
        ["Order", "Exposure check", "Remaining reservation", "Reasons"],
        state.order.map((o) => [
          esc(o.id.slice(-10)),
          pill(
            o.decision.allowed ? "Allowed" : "Denied",
            o.decision.allowed ? "" : "bad",
          ),
          [
            "RESERVED",
            "PARTIALLY_FILLED",
            "CANCEL_PENDING",
            "DISPATCH_PENDING",
            "UNKNOWN",
          ].includes(o.state)
            ? o.quantity - o.filled
            : 0,
          esc(o.decision.reason_codes.join(", ") || "Within limits"),
        ]),
      ),
    )
  );
}
function costs() {
  return (
    card(
      "Arrival benchmark attribution",
      table(
        ["Parent", "Filled", "VWAP", "Fees", "Cost", "Unfilled", "Quality"],
        state.tca.map((t) => [
          esc(t.parent_id.slice(-10)),
          t.filled,
          money(t.vwap_cents),
          money(t.fees_cents),
          money(t.cost_x2_cents === null ? null : t.cost_x2_cents / 2),
          t.unfilled,
          esc(t.quality),
        ]),
      ),
      "Side-adjusted slippage plus fees, in USD",
    ) +
    card(
      "Reconciliation",
      pretty(state.reconciliation),
      state.reconciliation.status,
    )
  );
}
const noReport =
  '<p class="empty">Run <code>make verify</code> to generate this component’s report.</p>';
async function lab() {
  const tabs = [
    "Options",
    "ETF baskets",
    "Digital assets",
    "Prediction markets",
  ];
  const keys = [
    "options-strategy-engine",
    "etf-arbitrage-simulator",
    "crypto-market-making-simulator",
    "prediction-market-analytics",
  ];
  const v = await component(keys[tabs.indexOf(tab)]);
  let body = noReport;
  if (v && tab === "Options")
    body =
      table(
        ["Spot", "Expiry P&L"],
        v.scenarios.map((r) => [
          money(r.spot_cents),
          money(r.expiry_pnl_cents),
        ]),
      ) +
      row(
        "Maximum loss",
        money(v.max_loss_cents),
        "Long-first partial-leg scenario",
      ) +
      pretty(v);
  if (v && tab === "ETF baskets")
    body =
      table(
        ["Result", "Episodes"],
        Object.entries(v.summary.status_counts).map(([s, n]) => [esc(s), n]),
      ) +
      row("Marked P&L", esc(v.summary.marked_pnl_usd), "USD") +
      pretty(v.summary);
  if (v && tab === "Digital assets")
    body = table(
      ["Regime", "Policy", "Queue", "Fills", "Inventory (lots)", "P&L (USD)"],
      v.sessions.flatMap((s) =>
        s.runs.map((r) => [
          esc(s.metadata.regime),
          esc(r.policy),
          esc(r.queue_model),
          r.fills,
          r.final_lots,
          esc(r.net_usd),
        ]),
      ),
    );
  if (v && tab === "Prediction markets")
    body =
      row(
        "Brier score",
        esc(v.evaluation.brier_score),
        v.evaluation.scored + " resolved forecasts scored",
      ) +
      table(
        ["Probability bin", "Forecasts", "Observed frequency"],
        v.evaluation.bins.map((b) => [
          b.lower + " – " + b.upper,
          b.count,
          esc(b.observed_frequency),
        ]),
      ) +
      pretty(v.markets);
  return (
    '<div class="tabs">' +
    tabs
      .map((t) => btn(t, "tab", t, false, tab === t ? "current" : ""))
      .join("") +
    "</div>" +
    card(tab, body, "Standalone synthetic research replay")
  );
}
async function intelligence() {
  const f = await component("ai-financial-research-agent"),
    e = await component("earnings-analysis-agent");
  return (
    card(
      "Filing research",
      f
        ? Object.entries(f.sections)
            .map(
              ([section, items]) =>
                `<h3>${esc(section.replaceAll("_", " "))}</h3>${items.map((item) => `<p>${esc(item.text)}</p><div class="code">${item.evidence_ids.map(esc).join(" · ")}</div>`).join("")}`,
            )
            .join("<br>") + pretty(f.evidence)
        : noReport,
      f ? f.company.name + " · " + f.as_of : "Synthetic filing",
    ) +
    card(
      "Earnings observations",
      e
        ? table(
            ["Period", "Metric", "Value", "Basis"],
            e.events.flatMap((r) =>
              r.observations
                .slice(0, 4)
                .map((o) => [
                  esc(o.period),
                  esc(o.metric),
                  esc(o.value) + " " + esc(o.unit),
                  esc(o.basis),
                ]),
            ),
          )
        : noReport,
    )
  );
}
let replayIndex = 0;
async function replayView() {
  const v = await component("nasdaq-order-book-reconstruction");
  if (!v) return card("ITCH top of book", noReport);
  const i = Math.min(replayIndex, v.updates.length - 1),
    current = v.updates[i];
  const bid = Number(current[7]),
    ask = Number(current[9]);
  const ticks = v.updates.slice(0, i + 1);
  return (
    card(
      "Replay clock",
      `<div class="actions">${btn("Restart", "replay", "first", i === 0)}${btn("Previous update", "replay", "prev", i === 0)}${btn("Next update", "replay", "next", i === v.updates.length - 1, "primary")}${btn("Go to checkpoint", "replay", "last", i === v.updates.length - 1)}</div><span class="code">${esc(current[2])} ns since midnight · source sequence ${esc(current[1])}</span>`,
      "Single-venue synthetic ITCH session",
    ) +
    card(
      "Displayed depth",
      `<div class="stats">${metric("Symbol", current[5], "Current update")}${metric("Bid size", bid, "Shares")}${metric("Ask size", ask, "Shares")}${metric("Imbalance", bid + ask ? ((bid - ask) / (bid + ask)).toFixed(3) : "—", "At the touch")}</div>` +
        table(
          ["Sequence", "Event", "Symbol", "Bid", "Bid size", "Ask", "Ask size"],
          ticks
            .slice()
            .reverse()
            .map((r) => [
              esc(r[1]),
              esc(r[3]),
              esc(r[5]),
              r[6] === "-" ? "—" : money(Number(r[6]) / 100),
              esc(r[7]),
              r[8] === "-" ? "—" : money(Number(r[8]) / 100),
              esc(r[9]),
            ]),
        ),
      "Top-of-book event stream",
    ) +
    card(
      "Verified end checkpoint",
      pretty(v.checkpoint),
      "Native replay compared with the golden book",
    )
  );
}
async function operations() {
  return (
    card(
      "Component registry",
      table(
        ["Capability", "Project", "Interface", "Verification"],
        registry.map((r) => [
          esc(r.capability),
          btn(r.component, "component", r.component, false, "small"),
          "v" + r.interface_version,
          pill(
            r.check?.status || "Pending",
            r.check?.status === "verified" ? "" : "warn",
          ),
        ]),
      ),
      "Select a project to inspect its actual output",
    ) +
    card(
      "Audit journal",
      table(
        ["Time (UTC)", "Event", "Actor", "Aggregate"],
        audit
          .slice(-30)
          .reverse()
          .map((e) => [
            time(e.occurred_ms),
            esc(e.event_type),
            esc(e.actor),
            esc(e.aggregate_id.slice(0, 18)),
          ]),
      ),
      "Latest 30 events",
      `<a download="audit.json" href="/api/v1/audit?view=${view}">Export JSON</a>`,
    )
  );
}
async function render() {
  const id = ++generation;
  el("nav")
    .querySelectorAll("button")
    .forEach((b) => b.classList.toggle("selected", b.dataset.id === section));
  el("title").textContent = titles[section] || section;
  el("crumb").textContent = section;
  el("date").textContent =
    new Date(state.session.now_ms).toISOString().slice(0, 10) +
    "  /  " +
    time(state.session.now_ms);
  const fn = {
    Overview: overview,
    Portfolio: portfolio,
    "Research lab": research,
    "Trading terminal": trading,
    "Order monitor": execution,
    "Risk controls": risk,
    "Market replay": replayView,
    "Cost analysis": costs,
    "Financial intelligence": intelligence,
    "Multi-asset lab": lab,
    Operations: operations,
  }[section];
  const html = await fn();
  if (id === generation) el("content").innerHTML = html;
}
async function refresh() {
  [state, registry, audit] = await Promise.all([
    api("/state?view=" + view),
    api("/integrations"),
    api("/audit?view=" + view),
  ]);
  await render();
}
async function act(a, id) {
  if (a === "nav") {
    section = id;
    location.hash = encodeURIComponent(id);
    await render();
    return;
  }
  if (a === "replay") {
    const v = await component("nasdaq-order-book-reconstruction");
    replayIndex =
      id === "first"
        ? 0
        : id === "last"
          ? v.updates.length - 1
          : replayIndex + (id === "next" ? 1 : -1);
    await render();
    return;
  }
  if (a === "tab") {
    tab = id;
    await render();
    return;
  }
  if (a === "component") {
    const v = await component(id);
    el("content").innerHTML = card(
      id,
      v ? pretty(v).replace("<details>", "<details open>") : noReport,
      "Interface v1",
      navButton("Operations"),
    );
    return;
  }
  if (a === "research") {
    await post("/research/tickets", { prompt: el("prompt").value });
  }
  if (a === "from-run") {
    const r = state.run.find((x) => x.id === id);
    await post("/proposals", { run_id: id, orders: r.orders });
    section = "Trading terminal";
  }
  if (a === "approve" || a === "submit") {
    const p = state.proposal.find((x) => x.id === id);
    await post(
      a === "approve" ? "/proposals/" + id + "/approve" : "/orders",
      a === "approve"
        ? { proposal_hash: p.proposal_hash }
        : { approval_id: id, proposal_hash: p.proposal_hash },
    );
  }
  if (a === "step") {
    let o = state.order.find((x) => x.id === id);
    if (!o.child) o = await post("/orders/" + id + "/prepare", {});
    if (o.state === "DISPATCH_PENDING")
      await post("/orders/" + id + "/deliver", {});
  }
  if (["cancel", "confirm_cancel", "recover"].includes(a))
    await post("/orders/" + id + "/" + a, {});
  if (a === "switch")
    await post("/risk/kill-switch", { enabled: !state.session.kill });
  if (a === "advance") await post("/clock/advance", { milliseconds: 31000 });
  if (a === "refreshQuotes")
    for (const q of state.quote)
      await post("/market/checkpoint", {
        symbol: q.symbol,
        sequence: q.sequence + 1,
        bid_cents: q.bid_cents,
        ask_cents: q.ask_cents,
        depth: { EAST: 48, WEST: 140 },
        checkpoint: true,
      });
  await refresh();
}
async function guarded(f) {
  if (locked) return;
  locked = true;
  el("alert").textContent = "";
  try {
    await f();
  } catch (e) {
    el("alert").textContent = e.message;
  } finally {
    locked = false;
  }
}
el("nav").innerHTML = Object.entries(groups)
  .map(
    ([g, items]) =>
      `<div class="group">${esc(g)}</div>${items.map(([label, icon]) => `<button data-action="nav" data-id="${esc(label)}"><span class="glyph" aria-hidden="true">${icon}</span>${esc(label)}</button>`).join("")}`,
  )
  .join("");
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-action]");
  if (b) guarded(() => act(b.dataset.action, b.dataset.id));
});
document.addEventListener("submit", (e) => {
  if (e.target.id !== "ticket") return;
  e.preventDefault();
  const data = new FormData(e.target);
  guarded(async () => {
    await post("/proposals", {
      orders: [
        {
          symbol: data.get("symbol"),
          side: data.get("side"),
          quantity: Number(data.get("quantity")),
          limit_cents: Number(data.get("limit")),
          algorithm: data.get("algorithm"),
        },
      ],
    });
    await refresh();
  });
});
document.addEventListener("change", (e) => {
  if (e.target.name === "symbol" || e.target.name === "side") {
    const f = e.target.form;
    f.elements.limit.value = snapQuote(f.elements.symbol.value)[
      f.elements.side.value === "buy" ? "ask_cents" : "bid_cents"
    ];
  }
});
el("view").onchange = () =>
  guarded(async () => {
    view = el("view").value;
    await refresh();
  });
el("auth").onclick = () => el("access").showModal();
el("access").addEventListener("close", () => {
  if (el("access").returnValue === "connect") token = el("token").value.trim();
  if (el("access").returnValue === "forget") token = "";
  el("token").value = "";
  el("auth").textContent = token ? "Token loaded" : "Access";
});
window.addEventListener("hashchange", () => {
  const s = decodeURIComponent(location.hash.slice(1));
  if (
    Object.values(groups)
      .flat()
      .some(([v]) => v === s)
  ) {
    section = s;
    render();
  }
});
guarded(async () => {
  const s = await api("/state");
  view = s.demo_available ? "demo" : "session";
  el("view").value = view;
  el("view").options[1].disabled = !s.demo_available;
  const hash = decodeURIComponent(location.hash.slice(1));
  if (
    Object.values(groups)
      .flat()
      .some(([v]) => v === hash)
  )
    section = hash;
  await refresh();
});
setInterval(() => {
  if (!locked && state?.ticket.some((t) => t.status === "queued"))
    guarded(refresh);
}, 1500);
