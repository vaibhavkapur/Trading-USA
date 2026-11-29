from decimal import Decimal
from html import escape

import plotly.graph_objects as go

STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f4f5f1;color:#192a30;font:15px/1.5 "Inter",system-ui,sans-serif}
main{max-width:1220px;margin:auto;padding:42px clamp(16px,4vw,60px)}header{border-bottom:2px solid #173e43;padding-bottom:18px}
h1{font-size:clamp(30px,4vw,50px);letter-spacing:-.05em;margin:0}h2{font-size:22px;letter-spacing:-.035em;margin:0 0 15px}
p{color:#40545a}header p{margin:6px 0}section{margin-top:26px;padding:22px;border:1px solid #cbd5ce;background:white;border-radius:6px}
.scroll{overflow-x:auto}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
th,td{padding:9px 10px;text-align:right;border-bottom:1px solid #e1e7e3;white-space:nowrap}th{color:#47615d;font-size:12px}
th:first-child,td:first-child{text-align:left}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,380px),1fr));gap:20px}
a{color:#075d61;text-underline-offset:3px}nav{display:flex;flex-wrap:wrap;gap:8px 20px}.meta{font-size:13px}
"""


def table(headers, rows):
    heads = "".join(f'<th scope="col">{escape(h)}</th>' for h in headers)
    body = []
    for row in rows:
        cells = "".join(f"<td>{escape(str(v))}</td>" for v in row)
        body.append(f"<tr>{cells}</tr>")
    return f'<div class="scroll"><table><thead><tr>{heads}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'


def number(value, places=2):
    return "—" if value is None else f"{Decimal(value):,.{places}f}"


def dashboard(report: dict) -> str:
    strategy = [r for r in report["attribution"] if r["dimension"] == "strategy"]
    covered = [r for r in strategy if r["shortfall_usd"] is not None]
    fig = go.Figure()
    for field, label, color in [
        ("arrival_cost_usd", "Executed slippage", "#166568"),
        ("opportunity_usd", "Unfilled opportunity", "#c98935"),
        ("fees_usd", "Fees", "#798cba"),
    ]:
        fig.add_bar(
            x=[r["bucket"] for r in covered],
            y=[float(r[field]) for r in covered],
            name=label,
            marker_color=color,
            hovertemplate="%{x} · $%{y:.4f}<extra>%{fullData.name}</extra>",
        )
    fig.update_layout(
        barmode="relative",
        template="plotly_white",
        height=290,
        margin={"l": 55, "r": 10, "t": 12, "b": 40},
        yaxis_title="Cost (USD)",
        xaxis_type="category",
        legend={"orientation": "h"},
        font_family="Inter, sans-serif",
    )
    chart = fig.to_html(
        full_html=False,
        include_plotlyjs=True,
        div_id="costs",
        config={"displayModeBar": False, "responsive": True},
    )
    by_strategy = table(
        ["Strategy", "Shortfall USD", "Shortfall bps", "Covered orders"],
        [
            (
                r["bucket"],
                number(r["shortfall_usd"]),
                number(r["shortfall_bps"]),
                f"{r['covered_records']}/{r['records']}",
            )
            for r in strategy
        ],
    )
    breakdowns = []
    for dim, title in [
        ("venue", "Venue attribution"),
        ("symbol", "Symbol attribution"),
        ("arrival_hour_utc", "Arrival hour · UTC"),
    ]:
        rows = [r for r in report["attribution"] if r["dimension"] == dim]
        content = table(
            ["Bucket", "Executed USD", "Unfilled USD", "Fees USD", "Shortfall USD"],
            [
                (
                    r["bucket"],
                    *(
                        number(r[k])
                        for k in (
                            "arrival_cost_usd",
                            "opportunity_usd",
                            "fees_usd",
                            "shortfall_usd",
                        )
                    ),
                )
                for r in rows
            ],
        )
        breakdowns.append(f"<section><h2>{title}</h2>{content}</section>")
    coverage = table(
        ["Benchmark / metric", "Covered", "Eligible"],
        [(k, v["covered"], v["eligible"]) for k, v in sorted(report["coverage"].items())],
    )
    exceptions = table(
        ["Order", "Fill", "Metric", "Reason"],
        [
            (o["order_id"], o["fill_id"] or "—", o["metric"], o["benchmark"]["flag"])
            for o in report["observations"]
            if o["benchmark"]["flag"]
        ],
    )
    order_table = table(
        [
            "Order",
            "Strategy",
            "Symbol",
            "Side",
            "Filled / requested",
            "Arrival bps",
            "VWAP bps",
            "Shortfall USD",
        ],
        [
            (
                o["order_id"],
                o["strategy"],
                o["symbol"],
                o["side"],
                f"{o['filled']} / {o['quantity']}",
                number(o["arrival_slippage_bps"]),
                number(o["vwap_deviation_bps"]),
                number(o["shortfall_usd"]),
            )
            for o in report["orders"]
        ],
    )
    links = ['<a href="report.json" download>Full report · JSON</a>']
    for name in ("orders", "fills", "markouts", "attribution"):
        for ext in ("csv", "parquet"):
            links.append(f'<a href="{name}.{ext}" download>{name.title()} · {ext.upper()}</a>')
    m = report["manifest"]
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Execution quality report</title>
<style>{STYLE}</style></head><body><main><header><h1>Execution quality report</h1>
<p>{escape(m["source"])} · {escape(m["session"])} · USD</p></header>
<section><h2>Strategy comparison</h2>{chart}{by_strategy}
<p class="meta">Positive shortfall is a cost. Bars show strategies with complete shortfall coverage. A dash indicates an unavailable metric.</p></section>
<section><h2>Parent orders</h2>{order_table}</section>{"".join(breakdowns)}
<div class="grid"><section><h2>Data coverage</h2>{coverage}</section><section><h2>Quality flags</h2>{exceptions}</section></div>
<section><h2>Download metrics</h2><nav>{"".join(links)}</nav></section></main></body></html>"""
