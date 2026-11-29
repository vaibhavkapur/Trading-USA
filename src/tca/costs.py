from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, localcontext

from .domain import ChildFill, ParentOrder
from .ingest import Replay
from .market import Market, MarketBenchmark

ZERO = Decimal(0)


def bps(cost: Decimal | None, basis: Decimal | None) -> Decimal | None:
    if cost is None or not basis:
        return None
    return (10000 * cost / basis).quantize(Decimal("0.000001"))


@dataclass(frozen=True)
class ExecutionCost:
    order_id: str
    strategy: str
    symbol: str
    side: str
    arrival: datetime
    horizon: datetime
    quantity: Decimal
    filled: Decimal
    unfilled: Decimal
    fill_notional_usd: Decimal
    arrival_mid: Decimal | None
    horizon_mid: Decimal | None
    market_vwap: Decimal | None
    decision_notional_usd: Decimal | None
    arrival_cost_usd: Decimal | None
    arrival_slippage_bps: Decimal | None
    opportunity_usd: Decimal | None
    fees_usd: Decimal
    shortfall_usd: Decimal | None
    shortfall_bps: Decimal | None
    vwap_cost_usd: Decimal | None
    vwap_deviation_bps: Decimal | None


@dataclass(frozen=True)
class Observation:
    order_id: str
    fill_id: str | None
    metric: str
    target: datetime
    benchmark: MarketBenchmark


@dataclass
class Analysis:
    orders: list[ExecutionCost]
    observations: list[Observation]


def order_cost(
    order: ParentOrder, fills: list[ChildFill], market: Market, observations: list[Observation]
) -> ExecutionCost:
    arrival = market.midpoint(order.symbol, order.arrival)
    vwap = market.window_vwap(order.symbol, order.arrival, order.horizon)
    observations.extend(
        [
            Observation(order.order_id, None, "arrival", order.arrival, arrival),
            Observation(order.order_id, None, "window_vwap", order.horizon, vwap),
        ]
    )
    filled = sum((f.quantity for f in fills), ZERO)
    notional = sum((f.price * f.quantity for f in fills), ZERO)
    fees = sum((f.fee for f in fills), ZERO)
    unfilled = order.quantity - filled
    sign = order.side.sign
    anchor = arrival.value
    arrival_cost = ZERO if not filled else None
    basis = None
    if anchor is not None:
        arrival_cost = sign * (notional - filled * anchor)
        basis = order.quantity * anchor

    opportunity = ZERO
    end_mid = None
    if unfilled:
        horizon = market.midpoint(order.symbol, order.horizon)
        end_mid = horizon.value
        observations.append(Observation(order.order_id, None, "horizon", order.horizon, horizon))
        opportunity = (
            None if anchor is None or end_mid is None else sign * unfilled * (end_mid - anchor)
        )
    shortfall = None
    if arrival_cost is not None and opportunity is not None:
        shortfall = arrival_cost + opportunity + fees

    vwap_basis = None if vwap.value is None else filled * vwap.value
    vwap_cost = None if not vwap_basis else sign * (notional - vwap_basis)
    return ExecutionCost(
        order.order_id,
        order.strategy,
        order.symbol,
        order.side.value,
        order.arrival,
        order.horizon,
        order.quantity,
        filled,
        unfilled,
        notional,
        anchor,
        end_mid,
        vwap.value,
        basis,
        arrival_cost,
        bps(arrival_cost, None if anchor is None else filled * anchor),
        opportunity,
        fees,
        shortfall,
        bps(shortfall, basis),
        vwap_cost,
        bps(vwap_cost, vwap_basis),
    )


def analyze(replay: Replay) -> Analysis:
    with localcontext() as ctx:
        ctx.prec = 64
        market = Market(replay.quotes, replay.trades, replay.settings.max_quote_age_seconds)
        children = defaultdict(list)
        for fill in replay.fills:
            children[fill.order_id].append(fill)
        observations = []
        orders = [order_cost(o, children[o.order_id], market, observations) for o in replay.orders]
        return Analysis(orders, observations)
