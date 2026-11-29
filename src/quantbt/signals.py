"""Pure close-time decisions shared by the fixture runner and LEAN."""

from decimal import Decimal


def target(strategy, closes, lookback, discount_bps, invested):
    """Return long/flat using only observable, split-adjusted trailing closes."""
    if strategy == "buy_hold":
        return True
    if len(closes) < lookback:
        return False
    average = sum(closes[-lookback:]) / lookback
    close = closes[-1]
    if strategy == "moving_average":
        return close > average
    if strategy == "mean_reversion":
        if invested:
            return close < average
        return close < average * (1 - Decimal(discount_bps) / 10000)
    raise ValueError(f"unknown strategy: {strategy}")
