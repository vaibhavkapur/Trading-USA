"""Self-contained, read-only HTML tear sheet, usable directly from disk."""

from html import escape
from importlib.resources import files
from string import Template

from .domain import Rejected
from .evaluation import benchmark_shock, comparison
from .optimizer import METHODS


def label(name):
    return name.replace("_", " ").capitalize()


def cells(*values):
    return "<tr>" + "".join(f"<td>{escape(str(v))}</td>" for v in values) + "</tr>"


def table(headers, rows):
    head = "".join(f'<th scope="col">{escape(v)}</th>' for v in headers)
    return f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>'


def render(policy, market, snap, proposal, explanation):
    current = snap.weights()
    target = proposal.target
    post = proposal.projection.snapshot.weights()
    drift = proposal.drift
    orders = proposal.orders
    comparison_rows = comparison(policy, market, snap, proposal)
    colors = ("green", "blue", "gold", "gray", "berry")
    exposure = []
    for i, (s, w) in enumerate(target.weights.items()):
        exposure.append(
            f'<tr><th scope="row">{escape(s)}</th><td>{current[s]:.2%}</td><td>{w:.2%}</td><td>{post[s]:.2%}</td><td>{(current[s] - w) * 100:+.2f}</td><td class="barcell"><div class="track"><i class="{colors[i % len(colors)]}" style="width:{w:.4%}"></i><b style="left:{current[s]:.4%}"></b></div></td></tr>'
        )
    try:
        before, after = benchmark_shock(policy, market)
        shock_summary = f"The fixture price shock moves benchmark drift from {before.max_drift:.2%} to {after.max_drift:.2%}."
    except Rejected as exc:
        shock_summary = f"Pre-shock benchmark unavailable. {escape(str(exc))}"
    strategies = []
    allocations = []
    windows = []
    for method in METHODS:
        row = comparison_rows[method]
        if "error" in row:
            strategies.append(cells(label(method), row["error"], "—", "—"))
            continue
        alt = row["proposal"]
        allocations.append(
            cells(
                label(method), *(f"{alt.target.weights[s]:.2%}" for s in target.weights)
            )
        )
        strategies.append(
            cells(
                label(method),
                f"{alt.target.annual_volatility:.2%}",
                f"{alt.projection.turnover:.2%}",
                f"${alt.projection.total_fees:.2f}",
            )
        )
        windows.append(
            "<details"
            + (" open" if method == target.method else "")
            + "><summary>"
            + label(method)
            + "</summary>"
            + table(
                ["Historical window (UTC)", "Gross", "Net"],
                "".join(
                    cells(
                        r["start"] + " → " + r["end"],
                        f"{r['gross']:+.2%}",
                        f"{r['net']:+.2%}",
                    )
                    for r in row["scenarios"]
                ),
            )
            + "</details>"
        )
    blotter = (
        table(
            ["Asset", "Side", "Shares", "Mark", "Fee"],
            "".join(
                cells(
                    o.symbol,
                    "Buy" if o.quantity > 0 else "Sell",
                    abs(o.quantity),
                    f"${o.price:.2f}",
                    f"${o.fee:.2f}",
                )
                for o in orders
            ),
        )
        if orders
        else "<p>No orders at this drift level and lot size.</p>"
    )
    return Template(
        files(__package__).joinpath("dashboard.html").read_text()
    ).substitute(
        as_of=escape(snap.as_of),
        method=label(target.method),
        nav=f"{snap.nav:,.2f}",
        vol=f"{target.annual_volatility:.2%}",
        turnover=f"{proposal.projection.turnover:.2%}",
        fees=f"{proposal.projection.total_fees:.2f}",
        threshold=f"{drift.threshold:.1%}",
        peak=f"{drift.max_drift:.2%}",
        exposure="".join(exposure),
        shock_summary=shock_summary,
        allocation_table=table(["Strategy", *target.weights], "".join(allocations)),
        blotter=blotter,
        strategy_table=table(
            ["Strategy", "Ann. volatility", "Turnover", "Fee"], "".join(strategies)
        ),
        scenarios="".join(windows),
        state="Awaiting approval" if orders else "No trade required",
        notes="".join("<li>" + escape(x) + "</li>" for x in explanation["sentences"]),
        source=escape(explanation["source"]),
        key=proposal.proposal_hash,
        expires=escape(proposal.expires_at),
        obs=len(market.history) - 1,
    )
