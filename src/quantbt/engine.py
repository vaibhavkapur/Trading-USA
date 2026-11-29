"""Single-asset, long-only deterministic ledger and standardized evaluation."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP

from .domain import (
    CENT,
    D,
    DatasetManifest,
    EquityPoint,
    EvaluationMetrics,
    ExperimentError,
    StrategyConfig,
    Trade,
    stamp,
)
from .signals import target


@dataclass(frozen=True)
class Result:
    trades: tuple[Trade, ...]
    equity: tuple[EquityPoint, ...]


def window(config: StrategyConfig, dataset: DatasetManifest):
    if (
        config.start < dataset.sessions[0].date
        or config.end > dataset.sessions[-1].date
    ):
        raise ExperimentError("evaluation window exceeds available dataset")
    return tuple(s for s in dataset.sessions if s.date <= config.end)


def replay(config: StrategyConfig, dataset: DatasetManifest) -> Result:
    cash, quantity = config.initial_cash_usd, 0
    closes, trades, equity = [], [], []
    pending = None
    for s in window(config, dataset):
        if s.split != 1:
            quantity *= s.split
            closes = [p / s.split for p in closes]
        cash += quantity * s.dividend
        if pending is not None:
            long, signal_time = pending
            if long != bool(quantity):
                rate = D(config.slippage_bps) / 10000
                price = max(
                    CENT,
                    (s.open * (1 + rate if long else 1 - rate)).quantize(
                        CENT, rounding=ROUND_HALF_UP
                    ),
                )
                delta = (
                    max(0, int((cash - config.fee_usd) // price)) if long else -quantity
                )
                if delta:
                    cash -= price * delta + config.fee_usd
                    quantity += delta
                    if cash < 0:
                        raise ExperimentError("proceeds cannot cover the exit fee")
                    trades.append(
                        Trade(
                            signal_time,
                            stamp(s.date, False),
                            delta,
                            price,
                            config.fee_usd,
                            "signal",
                        )
                    )
        closes.append(s.close)
        closes = closes[-config.lookback :]
        if s.date < config.start:
            continue
        close_time = stamp(s.date, True)
        if s.delist_cash is not None and quantity:
            trades.append(
                Trade(
                    close_time, close_time, -quantity, s.delist_cash, D(0), "delisting"
                )
            )
            cash += quantity * s.delist_cash
            quantity = 0
        equity.append(
            EquityPoint(close_time, cash, quantity, cash + quantity * s.close)
        )
        pending = (
            target(
                config.strategy,
                closes,
                config.lookback,
                config.entry_discount_bps,
                bool(quantity),
            ),
            close_time,
        )
    return Result(tuple(trades), tuple(equity))


def evaluate(result: Result, initial: D, benchmark_final: D) -> EvaluationMetrics:
    """Daily close returns include the first session relative to opening capital."""
    values = [p.equity_usd for p in result.equity]
    if not values or initial <= 0:
        raise ExperimentError(
            "metrics require observations and positive starting capital"
        )
    peak = previous = initial
    drawdown = D(0)
    returns = []
    for value in values:
        if previous <= 0:
            raise ExperimentError("cannot compute returns after account depletion")
        peak = max(peak, value)
        drawdown = max(drawdown, 1 - value / peak)
        returns.append(value / previous - 1)
        previous = value
    mean = sum(returns) / len(returns)
    squares = sum((r - mean) ** 2 for r in returns)
    sharpe = None
    if len(returns) > 1 and squares:
        sharpe = mean * D(252).sqrt() / (squares / (len(returns) - 1)).sqrt()
    net = values[-1] / initial - 1
    benchmark_return = benchmark_final / initial - 1
    gross = sum(
        abs(t.quantity) * t.price_usd for t in result.trades if t.reason == "signal"
    )
    average = sum(values) / len(values)

    def metric(x):
        return x.quantize(D("0.00000001"))

    return EvaluationMetrics(
        metric(net),
        metric(drawdown),
        metric(sharpe) if sharpe is not None else None,
        metric(gross / average) if average else D(0),
        sum((t.fee_usd for t in result.trades), D(0)),
        metric(benchmark_return),
        metric(net - benchmark_return),
    )
