"""An offline HTML report. Evidence excerpts link back to local filing rows."""

from decimal import Decimal
from html import escape
from urllib.parse import quote

from .replay import METRICS, money

STYLE = """
:root{color-scheme:light;--ink:#152e27;--muted:#51665d;--line:#ced8ce;--green:#175d47;--down:#9c4a35}
*{box-sizing:border-box}body{margin:0;background:#f5f5ef;color:var(--ink);font:16px/1.5 'Source Sans 3',system-ui,sans-serif}
main,header>div{max-width:1100px;margin:auto;padding:24px clamp(16px,4vw,46px)}header{background:#153b30;color:#fff}
h1,h2,h3{font-family:'STIX Two Text',Georgia,serif;line-height:1.15;font-weight:500}h1{font-size:clamp(32px,5vw,56px);margin:10px 0}
h2{font-size:32px;margin:12px 0 4px}h3{font-size:23px;margin:0 0 12px}header p{color:#cedecc;margin:0}select{font:inherit;padding:6px;background:white;border:1px solid var(--line);border-radius:4px;color:var(--ink)}
.cards,.pair{display:grid;gap:14px;margin:18px 0}.cards{grid-template-columns:repeat(3,1fr)}.pair{grid-template-columns:1.15fr 1fr}
.card,section.panel{background:#fff;border:1px solid var(--line);border-radius:8px;padding:18px;min-width:0}
.card strong{display:block;font:32px/1.5 'STIX Two Text',Georgia,serif}.muted,small{color:var(--muted)}
label{font-weight:600}.meta{margin:0;color:var(--muted)}section.panel{margin-bottom:14px}.pair section.panel{margin:0}
a{color:var(--green)}.refs a{font:13px ui-monospace,monospace;text-decoration:none;border-bottom:1px solid var(--line);margin-left:.35em}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}td,th{text-align:right;padding:8px;border-bottom:1px solid var(--line);white-space:nowrap}
td:first-child,th:first-child{text-align:left}th{color:var(--muted);font-size:13px}.scroll{overflow-x:auto}
ul{padding-left:1.3em}li{margin:6px 0}.bridge{display:grid;grid-template-columns:minmax(96px,1fr) 1fr auto;gap:8px;align-items:center;margin:9px 0}
.track{height:10px;position:relative;background:#edf1ea}.track i{position:absolute;height:100%;background:var(--green)}.track i.cost{background:var(--down)}
blockquote{border-left:3px solid var(--line);padding-left:12px;margin:4px 0}li:target{background:#fff3ca}
footer{border-top:1px solid var(--line);margin-top:20px;padding-top:12px;color:var(--muted)}
@media(max-width:700px){.pair,.cards{grid-template-columns:1fr}.cards{gap:6px}.card{padding:10px 14px}.card strong{display:inline;margin-left:12px;font-size:24px}.bridge{font-size:14px}}
@media print{article[hidden]{display:block}#picker{display:none}.panel,.card{break-inside:avoid}}
"""


def fmt(value, unit="USD"):
    if value is None:
        return "Unavailable"
    n = Decimal(value)
    if unit == "USD":
        return money(n)
    if unit == "USD/share":
        return f"${n:,.2f}"
    return f"{n:+,.2f}{unit}"


def render_event(report, index, source_dir):
    event = report["event"]
    evidence = {}

    def refs(sources):
        links = []
        for c in sources:
            key = (c["filing"], c["anchor"])
            if key not in evidence:
                evidence[key] = (len(evidence) + 1, c)
            n = evidence[key][0]
            links.append(f'<a href="#e{index}-{n}" aria-label="Evidence {n}">[{n}]</a>')
        return '<span class="refs">' + "".join(dict.fromkeys(links)) + "</span>"

    def panel(title, body):
        return f'<section class="panel"><h3>{title}</h3>{body}</section>'

    html = [
        f'<article id="release-{index}"><h2>{escape(event["period"])}</h2>',
        f'<p class="meta">{escape(event["form"])} · Filed <time>{escape(event["filed_at"])}</time></p><div class="cards">',
    ]
    comps = report["comparisons"]
    for metric in ("revenue", "operating_income", "diluted_eps"):
        c = next(
            x
            for x in comps
            if (x["metric"], x["basis"], x["window"]) == (metric, "GAAP", "QoQ")
        )
        html.append(
            f'<div class="card">{METRICS[metric]}<strong>{fmt(c["current"], c["unit"])}</strong><small>GAAP {refs(c["sources"])}</small></div>'
        )
    html.append("</div>")
    html.append(
        panel(
            "What changed",
            "<ul>"
            + "".join(
                f"<li>{escape(s['text'])} {refs(s['sources'])}</li>" for s in report["summary"]
            )
            + "</ul>",
        )
    )
    bridge = report["bridge"]
    bridge_html = escape(bridge.get("reason", ""))
    if bridge["status"] == "available":
        opening, rev, cost, closing = [
            Decimal(bridge[k])
            for k in ("opening_income", "revenue_change", "cost_contribution", "closing_income")
        ]
        legs = [
            ("Prior income", 0, opening, opening),
            ("Revenue change", opening, opening + rev, rev),
            ("Cost contribution", opening + rev, closing, cost),
            ("Current income", 0, closing, closing),
        ]
        floor = min(min(a, b) for _, a, b, _ in legs)
        span = max(max(a, b) for _, a, b, _ in legs) - floor or 1
        for label, a, b, value in legs:
            left = (min(a, b) - floor) * 100 / span
            width = abs(b - a) * 100 / span
            color = "cost" if value < 0 else ""
            bridge_html += f'<div class="bridge"><span>{label}</span><span class="track"><i class="{color}" style="left:{left:.2f}%;width:{width:.2f}%"></i></span><b>{money(value)}</b></div>'
    bridge_html += f"<p>Operating margin {fmt(bridge['margin_percent'], '%')} · {fmt(bridge['margin_change_pp'], ' pp')} QoQ {refs(bridge['sources'])}</p>"
    html.append('<div class="pair">' + panel("Operating income bridge", bridge_html))
    guidance_html = ""
    for g in report["guidance"]:
        guidance_html += f"<p>{escape(g['target'])} {escape(g['basis'])} revenue<br><b>{fmt(g['low'])} – {fmt(g['high'])}</b> · {escape(g['direction'])} {refs(g['sources'])}</p>"
        if g["prior_low"] is not None:
            guidance_html += f"<small>Previous {fmt(g['prior_low'])} – {fmt(g['prior_high'])} · Midpoint change {fmt(g['midpoint_change'])}</small>"
    consensus = report["consensus"]
    if consensus["status"] == "available":
        est = consensus["estimate"]
        consensus_html = f"{fmt(est['value'])} · {escape(est['provider'])} · {escape(est['as_of'])}<br>Actual less estimate {fmt(consensus['actual_minus_estimate'])} {refs(consensus['sources'])}"
    else:
        consensus_html = "Unavailable · " + escape(consensus["reason"])
    html.append(
        panel(
            "Guidance and consensus",
            (guidance_html or "<p>Guidance unavailable</p>")
            + f"<p>Quarterly revenue consensus<br><b>{consensus_html}</b></p>",
        )
        + "</div>"
    )
    rows = []
    for c in comps:
        unit = c["unit"]
        rows.append(
            f"<tr><td>{METRICS[c['metric']]}</td><td>{escape(c['basis'])}</td><td>{c['window']}</td><td>{fmt(c['previous'], unit)}</td><td>{fmt(c['current'], unit)}</td><td>{fmt(c['delta'], unit)}</td><td>{fmt(c['percent'], '%')}</td><td>{refs(c['sources'])}</td></tr>"
        )
    headers = ("Metric", "Basis", "Period", "Prior", "Current", "Change", "Growth", "Evidence")
    html.append(
        panel(
            "Quarter comparisons",
            '<div class="scroll"><table><thead><tr>'
            + "".join(f"<th>{h}</th>" for h in headers)
            + "</tr></thead><tbody>"
            + "".join(rows)
            + "</tbody></table></div>",
        )
    )
    if report["alerts"]:
        html.append(
            panel(
                "Disclosure notes",
                "<ul>"
                + "".join(
                    f"<li>{escape(a['message'])} {refs(a['sources'])}</li>"
                    for a in report["alerts"]
                )
                + "</ul>",
            )
        )
    entries = []
    for n, c in evidence.values():
        locator = escape(c["file"] + "#" + c["anchor"])
        href = escape(quote(source_dir + "/" + c["file"]) + "#" + quote(c["anchor"]))
        entries.append(
            f'<li id="e{index}-{n}"><b>{escape(c["filing"])}</b> · {escape(c["context"])}<blockquote>{escape(c["quote"])}</blockquote><small>{escape(c["filed_at"])} · <a href="{href}">{locator}</a></small></li>'
        )
    html.append(panel("Filing evidence", "<ol>" + "".join(entries) + "</ol>") + "</article>")
    return "".join(html)


def dashboard(replay, source_dir):
    events = replay["events"]
    options = "".join(
        f'<option value="release-{i}">{escape(r["event"]["period"])} · {escape(r["event"]["form"])} · {escape(r["event"]["filed_at"][:10])}</option>'
        for i, r in enumerate(events)
    )
    articles = (
        "".join(render_event(r, i, source_dir) for i, r in enumerate(events))
        or "<p>No earnings releases visible at this cutoff.</p>"
    )
    picker = (
        f'<div id="picker" hidden><label for="event">Release </label><select id="event">{options}</select></div>'
        if events
        else ""
    )
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(replay["issuer"])} · Earnings replay</title><style>{STYLE}</style></head><body><header><div>
<p>Earnings replay · {escape(replay["ticker"])}</p><h1>{escape(replay["issuer"])}</h1><p>Synthetic quarterly disclosures</p></div></header>
<main>{picker}{articles}<footer>Amounts in USD. EPS comparisons use the current quarter’s share basis.</footer></main>
<script>
const picker=document.getElementById('event'), articles=[...document.querySelectorAll('article')];
if(picker){{
  function show(id){{picker.value=id; articles.forEach(a=>a.hidden=a.id!==id);}}
  function fromHash(){{const el=document.getElementById(location.hash.slice(1));const article=el && el.closest('article');
    if(article){{show(article.id);el.scrollIntoView();}}else show(articles[articles.length-1].id);}}
  document.getElementById('picker').hidden=false;
  picker.addEventListener('change',()=>{{history.replaceState(null,'','#'+picker.value);show(picker.value);}});
  addEventListener('hashchange',fromHash);fromHash();
}}
</script></body></html>"""
