"""Self-contained offline HTML comparison with shared histogram bins across dates."""

import html
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from string import Template

from .domain import DatasetManifest, Settings


def histogram(values, low, high):
    counts = [0] * 8
    if not values:
        return '<p class="empty">No eligible observations</p>'
    for value in values:
        index = min(7, int(8 * (value - low) / (high - low))) if high > low else 0
        counts[index] += 1
    bars = []
    for i, count in enumerate(counts):
        left = low + i * (high - low) / 8
        right = low + (i + 1) * (high - low) / 8
        label = f"{left:.4g} to {right:.4g}, {count} of {len(values)}"
        bars.append(
            f'<span title="{label}" aria-label="{label}" style="height:{100 * count / len(values):.2f}%"></span>'
        )
    return (
        '<div class="plot" role="img" aria-label="Histogram of valid event observations">'
        + "".join(bars)
        + f'</div><div class="axis"><span>{low:.4g}</span><span>{high:.4g}</span></div>'
    )


def number(n):
    return "—" if n is None else f"{n:,.3f}".rstrip("0").rstrip(".")


def session_card(session, rows, horizons, limits, t0):
    metrics = [
        ("spread_usd", "Quoted spread", "USD"),
        ("depth_shares", "Displayed depth", "shares"),
        ("imbalance", "Book imbalance", ""),
    ]
    panels = []
    for field, label, unit in metrics:
        values = [getattr(r, field) for r in rows if getattr(r, field) is not None]
        median = statistics.median(values) if values else None
        panels.append(
            f'<div class="metric"><h4>{label}</h4><strong>{number(median)}</strong> {unit}'
            + histogram(values, *limits[field])
            + "</div>"
        )
    horizon_rows = []
    for h in horizons:
        reason = ", ".join(
            f"{k.replace('_', ' ')} {v}" for k, v in h["reasons"].items() if k != "covered"
        )
        horizon_rows.append(
            f"<tr><td>{h['horizon_ms']:,} ms</td><td>{number(h['mean_markout_bp'])}</td>"
            f"<td>{h['covered']}/{h['trades']} ({h['coverage']:.0%})</td></tr>"
            + (
                f'<tr><td colspan="3" class="note">{html.escape(reason)}</td></tr>'
                if reason
                else ""
            )
        )
    trades = [r for r in rows if r.kind == "trade"]
    signs = Counter(r.sign_source for r in trades)
    valid = sum(r.mid_usd is not None for r in rows)
    effective = horizons[0] if horizons else {}
    return f"""<article><header><h3>{session}</h3><small>{(rows[-1].ts_event - t0) / 1e9:.2f} s excerpt · {valid}/{len(rows)} valid book observations</small></header>
    <h4 class="sub">Liquidity distributions</h4><p class="note">Medians and event frequencies · common bin edges across sessions</p>
    <div class="metrics">{"".join(panels)}</div><h4 class="sub">Trade outcomes</h4>
    <p>Mean effective spread <b>{number(effective.get("mean_effective_spread_bp"))} bp</b>
    <small>({effective.get("effective_count", 0)}/{len(trades)} trades)</small></p>
    <table><thead><tr><th>Horizon</th><th>Mean markout, bp</th><th>Coverage</th></tr></thead>
    <tbody>{"".join(horizon_rows) or '<tr><td colspan="3">No trades</td></tr>'}</tbody></table>
    <p class="note">Trade signs · {signs["feed"]} supplied · {signs["quote_rule"]} inferred · {signs["unknown"]} unknown</p></article>"""


def dashboard(path: Path, rows, summary, manifest: DatasetManifest, settings: Settings):
    groups = defaultdict(lambda: defaultdict(list))
    stats = defaultdict(list)
    for row in rows:
        groups[row.instrument, row.scope][row.session].append(row)
    for record in summary:
        stats[record["instrument"], record["scope"], record["session"]].append(record)
    sections = []
    for i, ((symbol, scope), sessions) in enumerate(sorted(groups.items())):
        limits = {}
        for field in ("spread_usd", "depth_shares", "imbalance"):
            values = [
                getattr(r, field)
                for rs in sessions.values()
                for r in rs
                if getattr(r, field) is not None
            ]
            limits[field] = (min(values), max(values)) if values else (0, 0)
        cards = [
            session_card(date, rs, stats[symbol, scope, date], limits, rs[0].ts_event)
            for date, rs in sorted(sessions.items())
        ]
        scope_name = "Observed composite" if scope == "COMPOSITE" else scope
        sections.append(
            f'<section data-id="{i}" data-symbol="{symbol}" data-scope="{scope}"'
            + (" hidden" if i else "")
            + f"><h2>{symbol} <em>/</em> {scope_name}</h2>"
            + '<div class="sessions">'
            + "".join(cards)
            + "</div></section>"
        )
    options = "".join(
        f'<option value="{i}">{symbol} · {scope}</option>'
        for i, (symbol, scope) in enumerate(sorted(groups))
    )
    lineage = html.escape(json.dumps(manifest.provenance, sort_keys=True, indent=2))
    template = Path(__file__).with_name("dashboard.html").read_text()

    path.write_text(
        Template(template).substitute(
            source=html.escape(manifest.source),
            options=options,
            sections="".join(sections),
            venues=", ".join(manifest.venues),
            checksum=manifest.sha256,
            lineage=lineage,
            age=settings.max_quote_age_ms,
            window=settings.window_ms,
            entitlement=html.escape(manifest.entitlement),
        )
    )
