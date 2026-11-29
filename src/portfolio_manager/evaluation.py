"""Historical shock attribution against starting NAV, with a separate fee drag."""

from dataclasses import replace

from .desk import build
from .domain import D, Rejected
from .optimizer import METHODS, allocate, estimate
from .rebalance import monitor


def scenarios(market, before, projection):
    history = market.history
    n = len(history) - 1
    results = []
    # Partition the available returns into up to three contiguous windows.
    count = min(3, n)
    for i in range(count):
        start, first = history[i * n // count]
        end, last = history[(i + 1) * n // count]
        paper = projection.snapshot
        pnl = sum(
            paper.positions[s] * paper.prices[s] * (last[s] / first[s] - 1)
            for s in paper.positions
        )
        results.append(
            {
                "start": start[:10],
                "end": end[:10],
                "gross": pnl / before.nav,
                "net": (pnl - projection.total_fees) / before.nav,
            }
        )
    return results


def comparison(policy, market, snap, selected):
    rows = {}
    for method in METHODS:
        try:
            proposal = (
                selected
                if method == selected.target.method
                else build(policy, market, snap, method, selected.issued_at)
            )
            rows[method] = {
                "proposal": proposal,
                "scenarios": scenarios(market, snap, proposal.projection),
            }
        except Rejected as exc:
            rows[method] = {"error": str(exc)}
    return rows


def sensitivity(policy, market, snap, method):
    rows = []
    for level in (D(0), policy.shrinkage, D(1)):
        if any(row["shrinkage"] == level for row in rows):
            continue
        p = replace(policy, shrinkage=level)
        t = allocate(estimate(market, p), p, snap, method)
        rows.append(
            {
                "shrinkage": level,
                "weights": t.weights,
                "annual_volatility": t.annual_volatility,
            }
        )
    return rows


def benchmark_shock(policy, market):
    snap = market.snapshot
    at, prices = market.history[-1]
    before = replace(snap, as_of=at, prices=prices)
    benchmark = allocate(estimate(market, policy), policy, before, policy.benchmark)
    return monitor(before, benchmark, policy), monitor(snap, benchmark, policy)
