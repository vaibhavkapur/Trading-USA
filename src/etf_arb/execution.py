"""One unit per independent trial. Orders cross the prevailing top of book."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Optional

from .feed import ZERO, D, Episode
from .model import BasketValuation, BookError, Settings, milliseconds, value

BPS = D(10000)
YEAR_MS = D(365 * 86400 * 1000)
MICRO_USD = D("0.000001")


@dataclass(frozen=True)
class LegFill:
    symbol: str
    at: datetime
    requested: int  # signed shares, positive for buys
    filled: int
    mid: Decimal
    touch: Decimal
    price: Decimal
    fee: Decimal

    @property
    def principal(self):
        return self.filled * self.price


@dataclass(frozen=True)
class ArbitrageSignal:
    direction: str
    gross_mid_gap: Decimal
    crossed_edge: Decimal
    hedge_notional: Decimal
    fees: Decimal
    slippage: Decimal
    borrow: Decimal
    funding: Decimal
    conversion_fee: Decimal
    expected_net: Decimal


@dataclass
class Attempt:
    name: str
    decision: datetime
    close: datetime
    arrival: Optional[datetime] = None
    stage: str = "decision"
    status: str = "rejected"
    detail: str = ""
    valuation: Optional[BasketValuation] = None
    etf_mid: Optional[Decimal] = None
    signal: Optional[ArbitrageSignal] = None
    arrival_signal: Optional[ArbitrageSignal] = None
    fills: tuple[LegFill, ...] = ()


def order_sizes(frame, direction):
    basket = frame.basket
    side = 1 if direction == "create" else -1
    return {
        basket.etf: -side * basket.unit_shares,
        **{h.symbol: side * h.shares_per_unit for h in basket.holdings},
    }


def price_legs(frame, at, direction, cfg, *, limit_depth):
    fills = []
    for name, requested in order_sizes(frame, direction).items():
        quote = frame.quotes[name]
        sign = 1 if requested > 0 else -1
        touch, depth = (quote.ask, quote.ask_size) if sign > 0 else (quote.bid, quote.bid_size)
        quantity = min(depth, abs(requested)) if limit_depth else abs(requested)
        price = touch * (1 + sign * cfg.slippage_bps / BPS)
        fills.append(
            LegFill(
                name,
                at,
                requested,
                sign * quantity,
                quote.mid,
                touch,
                price,
                quantity * cfg.fee_per_share_usd,
            )
        )
    return tuple(fills)


def carry(fills, horizon, cfg):
    fraction = milliseconds(horizon) / YEAR_MS / BPS
    borrowed = sum((-leg.principal for leg in fills if leg.filled < 0), ZERO)
    funded = sum((leg.principal for leg in fills if leg.filled > 0), ZERO)
    return (
        (borrowed * cfg.borrow_bps_year * fraction).quantize(MICRO_USD),
        (funded * cfg.funding_bps_year * fraction).quantize(MICRO_USD),
    )


def estimate(frame, valuation, direction, horizon, cfg):
    basket = frame.basket
    etf = frame.quotes[basket.etf]
    if direction == "create":
        gap = etf.mid - valuation.mid
        crossed = etf.bid - valuation.ask
    else:
        gap = valuation.mid - etf.mid
        crossed = valuation.bid - etf.ask
    crossed *= basket.unit_shares
    legs = price_legs(frame, valuation.at, direction, cfg, limit_depth=False)
    hedge = sum(abs(leg.principal) for leg in legs if leg.symbol != basket.etf)
    fees = sum(leg.fee for leg in legs)
    slip = sum(leg.filled * (leg.price - leg.touch) for leg in legs)
    borrow, funding = carry(legs, horizon, cfg)
    net = crossed - fees - slip - borrow - funding - cfg.conversion_fee_usd
    return ArbitrageSignal(
        direction,
        gap * basket.unit_shares,
        crossed,
        hedge,
        fees,
        slip,
        borrow,
        funding,
        cfg.conversion_fee_usd,
        net,
    )


def enter(case: Episode, cfg: Settings):
    attempt = Attempt(case.name, case.decision, case.close)
    frame = case.snapshot(case.decision)
    try:
        valuation = value(frame, case.decision, cfg)
        attempt.valuation = valuation
        attempt.etf_mid = frame.quotes[frame.basket.etf].mid
        direction = "create" if attempt.etf_mid >= valuation.mid else "redeem"
        attempt.signal = estimate(frame, valuation, direction, case.close - case.decision, cfg)
        if attempt.signal.expected_net <= 0:
            raise BookError("cost_exceeds_edge", direction)
        for leg in price_legs(frame, case.decision, direction, cfg, limit_depth=True):
            if leg.requested < 0 and leg.symbol not in cfg.borrowable:
                raise BookError("borrow_unavailable", leg.symbol)
            if leg.filled != leg.requested:
                raise BookError("insufficient_depth", leg.symbol)
        attempt.stage = "arrival"
        if cfg.latency_ms >= milliseconds(case.close - case.decision):
            raise BookError("arrival_after_window", case.name)
        arrival = case.decision + timedelta(milliseconds=cfg.latency_ms)
        attempt.arrival = arrival
        book = case.snapshot(arrival)
        current = value(book, arrival, cfg)
        if current.version != valuation.version:
            raise BookError("basket_changed", case.name)
        attempt.arrival_signal = estimate(book, current, direction, case.close - arrival, cfg)
        if attempt.arrival_signal.expected_net <= 0:
            raise BookError("edge_lost", direction)
        attempt.fills = price_legs(book, arrival, direction, cfg, limit_depth=True)
        if all(leg.filled == 0 for leg in attempt.fills):
            raise BookError("no_liquidity", case.name)
        attempt.status = (
            "filled" if all(leg.filled == leg.requested for leg in attempt.fills) else "partial"
        )
        attempt.stage = "execution"
    except BookError as exc:
        attempt.status, attempt.detail = exc.reason, exc.detail
    return attempt
