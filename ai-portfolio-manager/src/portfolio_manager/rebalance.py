"""Lot-aware orders, a fixed-price paper ledger and execution checks."""

from dataclasses import dataclass, replace
from decimal import ROUND_CEILING, ROUND_FLOOR

from .domain import D, InvestmentPolicy, PortfolioSnapshot, digest, require
from .optimizer import AllocationTarget

CENT = D(".01")


@dataclass(frozen=True)
class DriftEvent:
    deviations: dict[str, D]
    max_drift: D
    threshold: D
    triggered: bool
    policy_breach: bool
    schema_version: int = 1


def monitor(snap, target, policy):
    current = snap.weights()
    deviations = {s: w - target.weights[s] for s, w in current.items()}
    peak = max(abs(x) for x in deviations.values())
    breach = current["CASH"] < policy.cash_floor or any(
        current[s] > a.cap for s, a in policy.assets.items()
    )
    return DriftEvent(
        deviations,
        peak,
        policy.drift_threshold,
        breach or (peak > 0 and peak >= policy.drift_threshold),
        breach,
    )


@dataclass(frozen=True)
class Order:
    symbol: str
    quantity: D  # signed shares
    price: D
    fee: D


def fee(qty, price, policy):
    return (abs(qty) * price * policy.cost_bps / 10000).quantize(
        CENT, rounding=ROUND_CEILING
    )


@dataclass(frozen=True)
class Projection:
    snapshot: PortfolioSnapshot
    turnover: D
    total_fees: D
    traded_notional: D


def project(
    snap: PortfolioSnapshot, orders: tuple[Order, ...], policy: InvestmentPolicy
):
    cash = snap.cash
    positions = snap.positions.copy()
    buys = sells = fees = D(0)
    seen = set()
    for order in orders:
        s, q = order.symbol, order.quantity
        require(
            s in policy.assets and s not in seen, "unknown or duplicate order symbol"
        )
        seen.add(s)
        require(
            q.is_finite() and q != 0 and q % policy.assets[s].lot == 0,
            "invalid lot size",
        )
        require(
            order.price == snap.prices[s] and order.fee == fee(q, order.price, policy),
            "price or fee mismatch",
        )
        value = q * order.price
        positions[s] += q
        cash -= value + order.fee
        require(positions[s] >= 0, "short position")
        buys += max(0, value)
        sells += max(0, -value)
        fees += order.fee
    after = replace(snap, cash=cash, positions=positions)
    require(
        after.nav > 0 and cash >= policy.cash_floor * after.nav,
        "post-trade cash floor breached",
    )
    require(
        all(
            positions[s] * snap.prices[s] <= a.cap * after.nav
            for s, a in policy.assets.items()
        ),
        "post-trade asset cap breached",
    )
    turnover = max(buys, sells) / snap.nav
    require(turnover <= policy.max_turnover, "rounded orders exceed turnover limit")
    return Projection(after, turnover, fees, buys + sells)


@dataclass(frozen=True)
class RebalanceProposal:
    issued_at: str
    expires_at: str
    source_hash: str
    policy_hash: str
    snapshot_hash: str
    target: AllocationTarget
    drift: DriftEvent
    orders: tuple[Order, ...]
    projection: Projection
    schema_version: int = 1

    @property
    def proposal_hash(self):
        return digest(self)


def orders_for(snap, target, policy):
    if not monitor(snap, target, policy).triggered:
        return ()
    # Size against a lower bound on post-fee NAV so buys at a binding cap
    # remain feasible even after upward cent rounding of every order fee.
    reserve = 2 * policy.max_turnover * snap.nav * policy.cost_bps / 10000
    if policy.cost_bps:
        reserve += len(policy.assets) * CENT
    budget = snap.nav - reserve
    require(budget > 0, "fee reserve exceeds NAV")
    orders = []
    for s, a in policy.assets.items():
        price = snap.prices[s]
        desired = budget * min(a.cap, target.weights[s]) / price
        ending = (desired / a.lot).to_integral_value(rounding=ROUND_FLOOR) * a.lot
        delta = ending - snap.positions[s]
        if delta:
            orders.append(Order(s, delta, price, fee(delta, price, policy)))
    return tuple(sorted(orders, key=lambda o: (o.quantity > 0, o.symbol)))
