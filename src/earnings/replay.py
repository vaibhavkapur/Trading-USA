"""Build independent, immutable reports at successive acceptance instants."""

from datetime import datetime
from typing import Optional

from .compare import compare, fact_for, operating_bridge
from .consensus import consensus
from .domain import VERSION, Alert, encode
from .extract import extract
from .feed import Feed

METRICS = {
    "revenue": "Revenue",
    "operating_income": "Operating income",
    "diluted_eps": "Diluted EPS",
}


def money(dollars):
    return f"${dollars / 1000000:,.2f}m"


def guidance_changes(current, previous):
    results = []
    for g in current.guidance:
        prior = (
            next(
                (
                    p
                    for p in previous.guidance
                    if (p.target, p.metric, p.basis) == (g.target, g.metric, g.basis)
                ),
                None,
            )
            if previous
            else None
        )
        change = None
        direction = "no comparable prior range"
        if prior:
            low, high = g.low - prior.low, g.high - prior.high
            change = (low + high) / 2
            if low == high == 0:
                direction = "maintained"
            elif min(low, high) >= 0:
                direction = "raised"
            elif max(low, high) <= 0:
                direction = "lowered"
            else:
                direction = "range reshaped"
        results.append(
            {
                "target": g.target,
                "metric": g.metric,
                "basis": g.basis,
                "unit": "USD",
                "low": g.low,
                "high": g.high,
                "prior_low": prior.low if prior else None,
                "prior_high": prior.high if prior else None,
                "direction": direction,
                "midpoint_change": change,
                "sources": (prior.source, g.source) if prior else (g.source,),
            }
        )
    return results


def report(feed, d, history, filings, estimates):
    event = d.event
    q = event.period
    prior = history.get(q.back(1))
    keys = {(metric, "GAAP") for metric in METRICS}
    for period in (q, q.back(1), q.back(4)):
        if period in history:
            keys.update((f.metric, f.basis) for f in history[period].facts)
    comparisons = [
        compare(history, q, metric, basis, window)
        for window in ("QoQ", "YoY")
        for metric, basis in sorted(keys)
    ]
    qoq = {c.metric: c for c in comparisons if c.window == "QoQ" and c.basis == "GAAP"}
    sales = qoq["revenue"]
    bridge = operating_bridge(sales, qoq["operating_income"])
    outlook = guidance_changes(d, filings[event.amends] if event.amends else prior)
    alerts = []
    notes = []
    for c in comparisons:
        if c.reason:
            alerts.append(
                Alert(
                    "comparison_unavailable",
                    f"{c.window} {c.basis} {METRICS[c.metric]}: {c.reason}.",
                    c.sources,
                )
            )
        if c.metric == "revenue" and c.basis == "GAAP" and c.delta is not None:
            movement = "rose" if c.delta > 0 else "fell" if c.delta < 0 else "was unchanged"
            phrase = f" by {money(abs(c.delta))}" if c.delta else ""
            notes.append(
                {
                    "text": f"{c.window} GAAP revenue {movement}{phrase} to {money(c.current)}.",
                    "sources": c.sources,
                }
            )
    for claim in d.claims:
        direction = (
            None
            if sales.delta is None
            else (
                "increased"
                if sales.delta > 0
                else "decreased"
                if sales.delta < 0
                else "was flat"
            )
        )
        if claim.direction != direction:
            message = (
                "Management's sequential revenue claim conflicts with the reported amounts."
                if direction
                else "Comparable amounts are unavailable to verify management's sequential revenue claim."
            )
            alerts.append(
                Alert(
                    "narrative_conflict" if direction else "unverified_claim",
                    message,
                    (claim.source,) + sales.sources,
                )
            )
    if not outlook:
        alerts.append(
            Alert("guidance_unavailable", "No supported guidance range in this filing.")
        )
    for g in outlook:
        notes.append(
            {
                "text": f"{g['target']} {g['basis']} revenue guidance: {money(g['low'])}–{money(g['high'])} ({g['direction']}).",
                "sources": g["sources"],
            }
        )
    cited = [s for c in comparisons for s in c.sources] + [
        s for g in outlook for s in g["sources"]
    ]
    for accession in sorted({s.filing for s in cited} | {event.id}):
        parent = filings[accession].event.amends
        if parent:
            sources = tuple(dict.fromkeys(s for s in cited if s.filing == accession))
            alerts.append(
                Alert(
                    "restatement",
                    f"{accession} amends {parent}. Figures reflect the version available at this event.",
                    sources,
                )
            )
    original = event
    while original.amends:
        original = filings[original.amends].event
    return encode(
        {
            "event": event,
            "observations": d.facts,
            "comparisons": comparisons,
            "bridge": bridge,
            "guidance": outlook,
            "consensus": consensus(
                estimates, feed.ticker, original, fact_for(history, q, "revenue", "GAAP")
            ),
            "summary": notes,
            "alerts": alerts,
        }
    )


def replay(
    feed: Feed, as_of: Optional[datetime] = None, estimates=(), include_amendments=False
):
    filings, history, reports = {}, {}, []
    for event in feed.events:
        if as_of and event.filed_at > as_of:
            break
        d = extract(feed, event)
        history[event.period] = filings[event.id] = d
        if event.form == "8-K" or (include_amendments and event.form == "8-K/A"):
            reports.append(report(feed, d, history, filings, estimates))
    return {
        "schema_version": VERSION,
        "issuer": feed.issuer,
        "ticker": feed.ticker,
        "as_of": encode(as_of),
        "events": reports,
    }
