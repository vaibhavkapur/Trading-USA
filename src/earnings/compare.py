"""Arithmetic for one event's visible statement versions."""

from dataclasses import replace
from decimal import Decimal
from typing import Dict, Optional

from .domain import Comparison, Disclosure, MetricObservation, Quarter

History = Dict[Quarter, Disclosure]


def fact_for(
    history: History, period: Quarter, metric: str, basis: str
) -> Optional[MetricObservation]:
    def lookup(q, duration):
        report = history.get(q)
        return (
            next(
                (
                    f
                    for f in report.facts
                    if (f.metric, f.basis, f.duration) == (metric, basis, duration)
                ),
                None,
            )
            if report
            else None
        )

    direct = lookup(period, "quarter")
    if direct:
        return direct
    total = lookup(period, "ytd")
    if not total:
        return None
    if period.quarter == 1:
        return replace(total, duration="quarter")
    if metric == "diluted_eps":
        return None
    prior_period = period.back(1)
    prior = lookup(prior_period, "ytd")
    if prior_period.quarter == 1 and not prior:
        prior = lookup(prior_period, "quarter")
    if not prior or history[prior_period].event.filed_at > history[period].event.filed_at:
        return None
    return replace(
        total,
        duration="quarter",
        value=total.value - prior.value,
        sources=total.sources + prior.sources,
    )


def compare(
    history: History, period: Quarter, metric: str, basis: str, window: str
) -> Comparison:
    current = fact_for(history, period, metric, basis)
    previous = fact_for(history, period.back({"QoQ": 1, "YoY": 4}[window]), metric, basis)
    sources = tuple(c for fact in (previous, current) if fact for c in fact.sources)
    old = previous.value if previous else None
    new = current.value if current else None
    delta = percent = reason = None
    if current is None or previous is None:
        reason = "Comparable quarter unavailable"
    else:
        if metric == "diluted_eps":
            old = old * previous.share_index / current.share_index
        delta = new - old
        if old > 0:
            percent = delta * 100 / old
        else:
            reason = "Percentage unavailable for a nonpositive baseline"
    return Comparison(
        metric,
        basis,
        window,
        "USD/share" if metric == "diluted_eps" else "USD",
        old,
        new,
        delta,
        percent,
        reason,
        sources,
    )


def operating_bridge(revenue: Comparison, income: Comparison):
    """Identity: operating income = revenue - implied net operating costs."""
    sources = tuple(dict.fromkeys(revenue.sources + income.sources))
    if revenue.delta is None or income.delta is None:
        return {
            "status": "unavailable",
            "reason": "Comparable GAAP amounts unavailable",
            "sources": sources,
        }

    def margin(profit, sales):
        return profit * Decimal(100) / sales if sales > 0 else None

    before = margin(income.previous, revenue.previous)
    after = margin(income.current, revenue.current)
    return {
        "status": "available",
        "unit": "USD",
        "opening_income": income.previous,
        "revenue_change": revenue.delta,
        "cost_contribution": income.delta - revenue.delta,
        "closing_income": income.current,
        "prior_margin_percent": before,
        "margin_percent": after,
        "margin_change_pp": after - before
        if after is not None and before is not None
        else None,
        "sources": sources,
    }
