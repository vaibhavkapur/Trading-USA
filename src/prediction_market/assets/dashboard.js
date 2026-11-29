"use strict";
const byId = id => document.getElementById(id);
const data = JSON.parse(byId("report").textContent);
const evaluation = data.evaluation;
const pct = v => v == null ? "—" : (Number(v) * 100).toFixed(1) + "%";
const fixed = (v, n) => v == null ? "—" : Number(v).toFixed(n);
const words = s => s.replaceAll("_", " ");
const utc = s => new Date(s).toISOString().slice(0, 16).replace("T", " ");
function element(tag, text, className) {
  const node = document.createElement(tag);
  node.textContent = text;
  if (className) node.className = className;
  return node;
}

byId("asof").textContent = utc(data.as_of);
for (const [name, value, detail] of [
  ["Catalog coverage", pct(evaluation.catalog_coverage), evaluation.scored + " of " + evaluation.contracts + " contracts scored"],
  ["Settlement coverage", pct(evaluation.determinate_coverage), evaluation.determinate + " determinate outcomes"],
  ["Brier score", fixed(evaluation.brier_score, 4), "Mean squared probability error"],
  ["Log loss", fixed(evaluation.log_loss, 4), "Natural log · lower is better"],
]) {
  const block = element("dl", "", "stat");
  const dd = element("dd", value);
  block.append(element("dt", name), dd);
  const caption = element("dd", "");
  caption.style.font = "inherit";
  caption.style.letterSpacing = "normal";
  caption.append(element("small", detail));
  block.append(caption);
  byId("stats").append(block);
}

const grid = "#e7ede8", green = "#007964";
const font = { family: "Inter, system-ui, sans-serif", color: "#36524f", size: 11 };
const plotConfig = {responsive: true, displayModeBar: false, scrollZoom: false};
const layout = {
  autosize: true, margin: {l: 54, r: 20, t: 18, b: 50},
  font, paper_bgcolor: "white", plot_bgcolor: "white", showlegend: false,
};
const probabilityAxis = {range: [0, 1], tickformat: ".0%", gridcolor: grid, zeroline: false};
const picker = byId("market");
for (const m of data.markets) {
  const opt = element("option", m.contract.ticker + " · " + m.contract.title);
  opt.value = m.contract.ticker;
  picker.append(opt);
}

function showHistory() {
  const view = data.markets.find(m => m.contract.ticker === picker.value);
  const f = view.forecast;
  const quotes = view.history;
  const x = quotes.map(q => q.observed_at);
  const price = v => v == null ? null : Number(v);
  const mids = quotes.map(q => q.yes_bid == null || q.yes_ask == null ? null :
    (Number(q.yes_bid) + Number(q.yes_ask)) / 2);
  const traces = [
    {x, y: quotes.map(q => price(q.yes_bid)), mode: "lines", line: {width: 0}, hoverinfo: "skip"},
    {x, y: quotes.map(q => price(q.yes_ask)), mode: "lines", line: {width: 0},
      fill: "tonexty", fillcolor: "rgba(0,121,100,.14)", hoverinfo: "skip"},
    {x, y: mids, mode: "lines+markers", line: {color: green, width: 3},
      hovertemplate: "%{x|%H:%M} UTC · YES %{y:.1%}<extra></extra>"},
  ];
  if (f.yes_mid != null) {
    traces.push({x: [f.cutoff], y: [Number(f.yes_mid)], mode: "markers",
      marker: {symbol: "diamond", size: 11, color: "#a26522"},
      hovertemplate: "Forecast cutoff · %{y:.1%}<extra></extra>"});
  }
  Plotly.react("history", traces, {...layout, xaxis: {type: "date", title: {text: "Observation time · UTC"}, gridcolor: grid},
    yaxis: {...probabilityAxis, title: {text: "YES probability"}},
    annotations: mids.every(v => v === null) ? [{text: "No two-sided quotes in this history",
      xref: "paper", yref: "paper", x: .5, y: .5, showarrow: false}] : [],
    shapes: [{type: "line", x0: f.cutoff, x1: f.cutoff, y0: 0, y1: 1, yref: "paper",
      line: {dash: "dot", color: "#927650", width: 1}}]}, plotConfig);
  const detail = byId("detail");
  detail.replaceChildren(element("strong", view.contract.title), element("p", view.contract.rule),
    element("p", "Settlement source · " + view.contract.settlement_source),
    element("p", "Forecast cutoff · " + utc(f.cutoff) + " UTC · " +
      (f.warnings.length ? f.warnings.map(words).join(", ") : "Eligible two-sided book")));
}
picker.addEventListener("change", showHistory);
showHistory();

const bins = evaluation.bins.filter(b => b.count > 0);
Plotly.react("calibration", [
  {x: [0, 1], y: [0, 1], mode: "lines", line: {color: "#aebdb4", dash: "dot"}, hoverinfo: "skip"},
  {x: bins.map(b => b.mean_probability), y: bins.map(b => b.observed_frequency),
    customdata: bins.map(b => b.count), mode: "markers", cliponaxis: false,
    marker: {size: bins.map(b => 8 + Math.min(16, 3 * Math.sqrt(b.count))), color: green},
    hovertemplate: "Forecast %{x:.1%}<br>Observed YES %{y:.1%}<br>%{customdata} scored<extra></extra>"},
], {...layout, xaxis: {...probabilityAxis, title: {text: "Mean forecast"}},
  yaxis: {...probabilityAxis, title: {text: "Observed YES rate"}}}, plotConfig);
byId("bins").textContent = bins.length + " of " + evaluation.bins.length +
  " bins populated. Each dot compares a bin’s mean forecast with its settled YES rate.";

function renderRows() {
  const filter = byId("filter").value;
  const body = byId("rows");
  body.replaceChildren();
  for (const m of data.markets) {
    const ticker = m.contract.ticker;
    const state = evaluation.disposition[ticker];
    if ((filter === "scored" && state !== "scored") || (filter === "excluded" && state === "scored")) continue;
    const f = m.forecast, q = f.quote;
    const row = document.createElement("tr"), first = document.createElement("td");
    const button = element("button", ticker);
    button.title = "Inspect " + m.contract.title;
    button.onclick = () => {
      picker.value = ticker;
      showHistory();
      picker.focus();
      picker.scrollIntoView({block: "center"});
    };
    first.append(button); row.append(first);
    for (const v of [pct(f.yes_mid), fixed(f.spread_usd, 4), q ? q.bid_depth + " / " + q.ask_depth : "—",
      q ? q.volume_contracts : "—", m.resolution ? m.resolution.outcome : "unresolved"]) row.append(element("td", v));
    const stateCell = element("td", "");
    stateCell.append(element("span", words(state), state === "scored" ? "pill ok" : "pill"));
    row.append(stateCell); body.append(row);
  }
}
byId("filter").onchange = renderRows;
renderRows();

for (const check of data.consistency) {
  const title = data.events.find(e => e.id === check.event_id).title;
  const checkText = check.bid_sum_usd == null ? "Insufficient aligned quotes" :
    "Combined bid $" + fixed(check.bid_sum_usd, 2) + " / ask $" + fixed(check.ask_sum_usd, 2) +
    " against a $1.00 total payout · " + words(check.status);
  byId("checks").append(element("p", title + " — " + checkText));
}
if (!data.consistency.length) byId("checks").textContent = "No exhaustive outcome groups in this catalog.";
byId("foot").textContent = data.provenance.dataset + " · " + data.provenance.entitlement +
  " · Replay " + data.replay_sha256.slice(0, 12);
