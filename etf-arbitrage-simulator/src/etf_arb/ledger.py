"""USD double-entry identities for a zero-opening-cash incremental trade ledger."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Optional

from .execution import Attempt, carry, enter, order_sizes
from .feed import ZERO, D, Episode, InputError
from .model import BookError, Settings, value


@dataclass(frozen=True)
class InventoryExposure:
    positions: dict[str, int]
    marked_value: Decimal
    mismatch_shares: dict[str, Decimal]
    gross_tracking_exposure: Decimal
    hedge_tracking_pnl: Decimal


@dataclass(frozen=True)
class Attribution:
    market_move: Decimal
    conversion_value: Decimal
    spread: Decimal
    slippage: Decimal
    commissions: Decimal
    borrow: Decimal
    funding: Decimal
    conversion_fee: Decimal

    @property
    def total(self):
        return (
            self.market_move
            + self.conversion_value
            - self.spread
            - self.slippage
            - self.commissions
            - self.borrow
            - self.funding
            - self.conversion_fee
        )


@dataclass(frozen=True)
class Settlement:
    close_version: int
    converted_units: int
    entry_cash: Decimal
    pre_conversion_shares: dict[str, int]
    close_marks: dict[str, Decimal]
    cash: Decimal
    inventory: InventoryExposure
    pnl: Decimal
    attribution: Attribution


@dataclass(frozen=True)
class Result:
    attempt: Attempt
    settlement: Optional[Settlement]


def settle(case: Episode, attempt: Attempt, cfg: Settings):
    entry = case.snapshot(attempt.arrival)
    close = case.snapshot(case.close)
    try:
        value(close, case.close, cfg)
    except BookError as exc:
        raise InputError(f"{case.name}: cannot mark open positions at close: {exc}") from exc
    basket = close.basket
    etf = basket.etf
    marks = {name: q.mid for name, q in close.quotes.items()}
    legs = attempt.fills
    positions = {leg.symbol: leg.filled for leg in legs}
    # Feed v1 changes only by forward splits. Carry shares through each effective factor.
    original = {h.symbol: h.shares_per_unit for h in entry.basket.holdings}
    factors = {h.symbol: h.shares_per_unit // original[h.symbol] for h in basket.holdings}
    for name, factor in factors.items():
        positions[name] *= factor
    pre_conversion = positions.copy()
    market_move = sum(
        positions[leg.symbol] * marks[leg.symbol] - leg.filled * leg.mid for leg in legs
    )
    commissions = sum(leg.fee for leg in legs)
    entry_cash = -sum(leg.principal for leg in legs) - commissions
    borrow, funding = carry(legs, case.close - attempt.arrival, cfg)
    cash = entry_cash - borrow - funding
    conversion_value = conversion_fee = ZERO
    converted = 0
    direction = attempt.signal.direction
    required = order_sizes(close, direction)
    if positions == required:
        converted = 1
        cash_exchange = -basket.cash_usd if direction == "create" else basket.cash_usd
        conversion_value = cash_exchange - sum(q * marks[name] for name, q in required.items())
        conversion_fee = cfg.conversion_fee_usd
        cash += cash_exchange - conversion_fee
        for name, quantity in required.items():
            positions[name] -= quantity

    marked = sum(q * marks[name] for name, q in positions.items())
    residual = {
        h.symbol: D(positions[h.symbol])
        + D(positions[etf] * h.shares_per_unit) / basket.unit_shares
        for h in basket.holdings
    }
    exposure = InventoryExposure(
        positions,
        marked,
        residual,
        sum(abs(q) * marks[name] for name, q in residual.items()),
        sum(
            q * (marks[name] - entry.quotes[name].mid / factors[name])
            for name, q in residual.items()
        ),
    )
    attribution = Attribution(
        market_move,
        conversion_value,
        sum(leg.filled * (leg.touch - leg.mid) for leg in legs),
        sum(leg.filled * (leg.price - leg.touch) for leg in legs),
        commissions,
        borrow,
        funding,
        conversion_fee,
    )
    pnl = cash + marked
    if pnl != attribution.total:
        raise ArithmeticError(f"{case.name}: ledger and attribution disagree")
    return Settlement(
        basket.version,
        converted,
        entry_cash,
        pre_conversion,
        marks,
        cash,
        exposure,
        pnl,
        attribution,
    )


def run_episode(case: Episode, cfg: Settings):
    attempt = enter(case, cfg)
    return Result(
        attempt, settle(case, attempt, cfg) if attempt.status in ("filled", "partial") else None
    )
