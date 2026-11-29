"""Render the report into one offline HTML document."""

from html import escape

CSS = """
:root{color-scheme:light;--ink:#142b2c;--paper:#f7f6ef;--line:#c9cfc4;--teal:#006e65;--rust:#9b402c}
*{box-sizing:border-box}body{margin:0;color:var(--ink);background:var(--paper);font:16px/1.5 'Inter',system-ui,sans-serif}
main{max-width:1120px;margin:auto;padding:40px clamp(16px,5vw,64px) 64px}h1,h2{font-family:'Source Sans 3',system-ui,sans-serif;line-height:1.14;letter-spacing:-.04em}
h1{font-size:clamp(2.3rem,6vw,4.6rem);margin:0 0 8px}h2{margin:38px 0 14px;font-size:1.65rem}
h3{font-size:1rem}p{margin:6px 0 16px}.meta,small{color:#475f5d}.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:20px;padding:18px 0;border-block:1px solid var(--line)}
.metrics strong{display:block;font:600 1.8rem/1.25 'IBM Plex Mono',monospace}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th,td{text-align:right;padding:9px 10px;border-bottom:1px solid var(--line);white-space:nowrap}th:first-child,td:first-child{text-align:left}
th{font-size:.84rem;color:#425857}.loss{color:var(--rust)}.gain{color:var(--teal)}
details{border-bottom:1px solid var(--line);padding:12px 0}summary{cursor:pointer;font-weight:600}
figure{margin:0}.chart{max-width:780px}.chart-row{display:grid;grid-template-columns:minmax(110px,1fr) 2fr 92px;align-items:center;gap:10px;margin:8px 0}
.track{position:relative;height:22px;background:linear-gradient(to right,transparent 49.8%,#849a91 49.8%,#849a91 50.2%,transparent 50.2%)}
.bar{position:absolute;height:8px}.gross{background:#6a807f;top:2px}.net{background:var(--teal);top:12px}.neg{background:var(--rust)}
.key{font-size:.85rem}.key i{display:inline-block;width:16px;height:6px;margin:0 4px 2px 10px}
@media(max-width:580px){main{padding-top:22px}.chart-row{font-size:.82rem;gap:4px}.metrics{gap:12px}}
"""


def money(value):
    return "—" if value is None else f"{value:,.2f}"


def table(headers, rows):
    head = "".join(f"<th scope='col'>{escape(h)}</th>" for h in headers)
    body = "".join(
        "<tr>" + "".join(f"<td>{escape(str(cell))}</td>" for cell in row) + "</tr>" for row in rows
    )
    return f"<div class='scroll'><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"


def chart(episodes):
    items = [
        (r["attempt"]["name"], r["attempt"]["signal"]) for r in episodes if r["attempt"]["signal"]
    ]
    if not items:
        return "<p>No synchronized decision books.</p>"
    extent = max(1, *(abs(s[k]) for _, s in items for k in ("gross_mid_gap", "expected_net")))
    rows = []
    for name, signal in items:
        bars = []
        for key, kind in (("gross_mid_gap", "gross"), ("expected_net", "net")):
            v = signal[key]
            width = abs(v) / extent * 50
            left = 50 - width if v < 0 else 50
            bars.append(
                f"<span class='bar {kind} {'neg' if v < 0 else ''}' style='left:{left:.3f}%;width:{width:.3f}%'></span>"
            )
        gross, net = money(signal["gross_mid_gap"]), money(signal["expected_net"])
        rows.append(
            f"<div class='chart-row'><span>{escape(name)}</span><span class='track' aria-hidden='true'>{''.join(bars)}</span><span>{gross} / {net}</span></div>"
        )
    return (
        "<figure class='chart'><figcaption class='key'>USD per unit · <i class='gross'></i>Midpoint gap / <i class='net'></i>Expected net</figcaption>"
        + "".join(rows)
        + "</figure>"
    )


def dashboard(report):
    stats, episodes = report["summary"], report["episodes"]
    outcomes, details = [], []
    for row in episodes:
        a, ledger = row["attempt"], row["settlement"]
        v, signal = a["valuation"], a["signal"]
        outcomes.append(
            [
                a["name"],
                money(a["etf_mid"]),
                money(v["mid"] if v else None),
                signal["direction"] if signal else "—",
                a["status"].replace("_", " "),
                money(ledger["pnl"] if ledger else None),
            ]
        )
        history = table(
            [
                "Quote time · UTC",
                "Basket version",
                "ETF mid",
                "Basket bid",
                "Basket mid",
                "Basket ask",
                "Book",
            ],
            [
                [
                    point["at"].strftime("%H:%M:%S.%f")[:-3],
                    point["version"],
                    money(point["etf_mid"]),
                    *(
                        money(point["valuation"][key] if point["valuation"] else None)
                        for key in ("bid", "mid", "ask")
                    ),
                    point["status"].replace("_", " "),
                ]
                for point in row["history"]
            ],
        )
        if not ledger:
            details.append(
                f"<details><summary>{escape(a['name'])} · {escape(a['status'].replace('_', ' '))}</summary>{history}</details>"
            )
            continue
        legs = table(
            ["Instrument", "Requested", "Filled", "Fill price", "Fee"],
            [
                [
                    leg["symbol"],
                    leg["requested"],
                    leg["filled"],
                    f"{leg['price']:.5f}",
                    money(leg["fee"]),
                ]
                for leg in a["fills"]
            ],
        )
        attribution = table(
            ["P&L attribution", "USD"],
            [
                (
                    k.replace("_", " "),
                    f"{(v if k in ('market_move', 'conversion_value') else -v):,.6f}",
                )
                for k, v in ledger["attribution"].items()
            ],
        )
        positions = ", ".join(
            f"{name} {q:+d}" for name, q in ledger["inventory"]["positions"].items()
        )
        details.append(
            f"<details><summary>{escape(a['name'])} · {money(ledger['pnl'])} USD</summary>{history}{legs}<p>Closing positions: {escape(positions)}. Gross tracking exposure: {money(ledger['inventory']['gross_tracking_exposure'])} USD. Hedge tracking P&amp;L: {money(ledger['inventory']['hedge_tracking_pnl'])} USD.</p>{attribution}</details>"
        )
    sensitivity = table(
        ["Assumptions", "Executed", "Converted units", "Settled P&L", "Open P&L", "Total P&L"],
        [
            [
                r["name"],
                r["executed"],
                r["converted_units"],
                money(r["settled_pnl_usd"]),
                money(r["open_trade_marked_pnl_usd"]),
                money(r["marked_pnl_usd"]),
            ]
            for r in report["sensitivity"]
        ],
    )
    timeline = table(
        ["Episode", "ETF mid", "Basket estimate", "Direction", "Outcome", "Marked P&L"], outcomes
    )
    when = episodes[0]["attempt"]["decision"].strftime("%d %b %Y")
    cfg = report["settings"]
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ETF arbitrage replay</title><style>{CSS}</style></head><body><main>
<header><h1>ETF arbitrage replay</h1><p class="meta">Synthetic market · {when} UTC · {cfg["latency_ms"]} ms execution latency</p></header>
<section class="metrics"><div><small>Executed episodes</small><strong>{stats["executed"]} / {stats["episodes"]}</strong></div><div><small>Settled P&amp;L · USD</small><strong>{money(stats["settled_pnl_usd"])}</strong></div><div><small>Open P&amp;L · USD</small><strong>{money(stats["open_trade_marked_pnl_usd"])}</strong></div><div><small>Total marked P&amp;L · USD</small><strong>{money(stats["marked_pnl_usd"])}</strong></div></section>
<section><h2>From price gap to executable edge</h2>{chart(episodes)}</section>
<section><h2>Replay outcomes</h2>{timeline}</section>
<section><h2>Quotes, fills and attribution</h2>{"".join(details) or "<p>No fills.</p>"}</section>
<section><h2>Sensitivity to assumptions</h2>{sensitivity}</section>
<footer><p class="meta">Independent one-unit trials. Residual positions use closing midpoints. Conversion and financing are simulated.</p></footer></main></body></html>
"""
