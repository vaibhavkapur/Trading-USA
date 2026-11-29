"""Point-in-time selection and top-of-book diagnostics."""

from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

import duckdb

from .domain import (
    Instant,
    MarketContract,
    Policy,
    Price,
    QuoteSnapshot,
    Record,
    Replay,
    Resolution,
)


class ForecastObservation(Record):
    cutoff: Instant
    quote: QuoteSnapshot | None
    yes_mid: Decimal | None
    no_mid: Decimal | None
    spread_usd: Price | None
    warnings: list[str]


class MarketView(Record):
    contract: MarketContract
    forecast: ForecastObservation
    resolution: Resolution | None
    history: list[QuoteSnapshot]


def midpoint(q: QuoteSnapshot) -> Decimal | None:
    if q.yes_bid is None or q.yes_ask is None:
        return None
    return (q.yes_bid + q.yes_ask) / 2


def observation(cutoff, quote, policy, unavailable=None) -> ForecastObservation:
    warnings = []
    mid = spread = None
    if unavailable:
        warnings.append(unavailable)
    elif quote is None:
        warnings.append("missing_quote")
    else:
        if cutoff - quote.observed_at > timedelta(minutes=policy.max_quote_age_minutes):
            warnings.append("stale_quote")
        mid = midpoint(quote)
        if mid is None:
            warnings.append(
                "empty_book" if quote.bid_depth + quote.ask_depth == 0 else "one_sided"
            )
        else:
            spread = quote.yes_ask - quote.yes_bid
            if min(quote.bid_depth, quote.ask_depth) < policy.min_side_depth:
                warnings.append("thin_depth")
            if spread > policy.max_spread_usd:
                warnings.append("wide_spread")
    return ForecastObservation(
        cutoff=cutoff,
        quote=quote,
        yes_mid=mid,
        no_mid=None if mid is None else 1 - mid,
        spread_usd=spread,
        warnings=warnings,
    )


def market_views(replay: Replay, policy: Policy) -> list[MarketView]:
    resolutions = {
        r.ticker: r for r in replay.resolutions if r.resolved_at <= replay.as_of
    }
    histories = defaultdict(list)
    for q in replay.quotes:
        if q.available_at <= replay.as_of:
            histories[q.ticker].append(q)

    # Evaluate both market time and first availability. A late delivery may carry
    # an older market timestamp and must never displace a fresher observation.
    with duckdb.connect(":memory:") as db:
        db.execute(
            "CREATE TABLE quotes (id INTEGER, ticker VARCHAR, observed TIMESTAMPTZ, received TIMESTAMPTZ)"
        )
        db.execute("CREATE TABLE cutoffs (ticker VARCHAR, cutoff TIMESTAMPTZ)")
        if replay.quotes:
            db.executemany(
                "INSERT INTO quotes VALUES (?,?,?,?)",
                [
                    (i, q.ticker, q.observed_at, q.available_at)
                    for i, q in enumerate(replay.quotes)
                ],
            )
        lead = timedelta(minutes=policy.lead_minutes)
        db.executemany(
            "INSERT INTO cutoffs VALUES (?,?)",
            [(m.ticker, m.close_at - lead) for m in replay.contracts],
        )
        selected = dict(
            db.execute(
                """
            SELECT ticker, id FROM quotes JOIN cutoffs USING (ticker)
            WHERE received <= cutoff AND cutoff <= ?
            QUALIFY row_number() OVER (
                PARTITION BY ticker ORDER BY observed DESC, received DESC
            ) = 1
        """,
                [replay.as_of],
            ).fetchall()
        )

    result = []
    for m in replay.contracts:
        cutoff = m.close_at - lead
        settlement = resolutions.get(m.ticker)
        end = min(m.close_at, settlement.resolved_at) if settlement else m.close_at
        history = sorted(
            (q for q in histories[m.ticker] if q.available_at < end),
            key=lambda q: (q.observed_at, q.available_at),
        )
        reason = None
        if cutoff > replay.as_of:
            reason = "cutoff_pending"
        elif settlement and settlement.resolved_at <= cutoff:
            reason = "already_resolved"
        quote = None
        if not reason and m.ticker in selected:
            quote = replay.quotes[selected[m.ticker]]
        result.append(
            MarketView(
                contract=m,
                forecast=observation(cutoff, quote, policy, reason),
                resolution=settlement,
                history=history,
            )
        )
    return result
