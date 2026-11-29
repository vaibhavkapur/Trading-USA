"""Two-leg next-close replay. All ledger fields ending in _cents are integer USD cents."""

from collections import deque
from dataclasses import dataclass
from datetime import datetime
from math import floor
from typing import Callable

from .config import Config
from .data import ResearchError, Session
from .model import ModelVersion, zscore

Gate = Callable[[float, float], float]


@dataclass(frozen=True)
class Position:
    a: int = 0
    b: int = 0

    def value(self, a: int, b: int) -> int:
        return self.a * a + self.b * b


FLAT = Position()


@dataclass(frozen=True)
class Signal:
    as_of: datetime
    target: Position
    reason: str
    z: float | None = None
    prediction: float | None = None


@dataclass(frozen=True)
class DayResult:
    close: datetime
    regime: str
    position: Position
    signal: Signal | None
    event: str
    gross_pnl_cents: int
    fees_cents: int
    slippage_cents: int
    borrow_cents: int
    turnover_cents: int
    gross_exposure_cents: int
    net_exposure_cents: int
    cash_cents: int
    equity_cents: int

    @property
    def net_pnl_cents(self):
        return self.gross_pnl_cents - self.fees_cents - self.slippage_cents - self.borrow_cents


@dataclass(frozen=True)
class BacktestRun:
    strategy: str
    cost_multiplier: int
    days: list[DayResult]


def charge(notional: int, bps: int, divisor: int = 10000) -> int:
    return (notional * bps + divisor // 2) // divisor


def decide(day, model, history, pos, age, cfg, gate, recent):
    spread = model.spread(day)
    z = zscore(spread, history, cfg.lookback)
    delta = spread - history[-1]
    history.append(spread)
    if pos != FLAT:
        side = 1 if pos.a > 0 else -1
        if age + 1 >= cfg.max_hold:
            return Signal(day.close, FLAT, "max_hold", z)
        if z is not None and side * z >= -cfg.exit_z:
            return Signal(day.close, FLAT, "mean_exit", z)
        return None
    if z is None or abs(z) < cfg.entry_z:
        return None
    side = -1 if z > 0 else 1
    prediction = gate(z, delta) if gate else None
    if prediction is not None and side * prediction <= 0:
        return Signal(day.close, FLAT, "ridge_veto", z, prediction)
    a, b = (day.quotes[s] for s in model.pair)
    ratio = model.hedge * b.factor / a.factor
    units = floor(cfg.budget_cents / (a.cents + ratio * b.cents))
    # Express trailing volumes in current raw-share units across any split.
    capacity = []
    for symbol, quote in zip(model.pair, (a, b), strict=True):
        minimum = min(
            d.quotes[symbol].volume * quote.factor // d.quotes[symbol].factor for d in recent
        )
        capacity.append(minimum * cfg.participation_bps // 10000)
    units = min(units, capacity[0], floor(capacity[1] / ratio))
    hedge = floor(units * ratio)
    if min(units, hedge) < 1:
        return Signal(day.close, FLAT, "below_lot", z, prediction)
    return Signal(day.close, Position(side * units, -side * hedge), "entry", z, prediction)


def replay(
    train: list[Session],
    test: list[Session],
    model: ModelVersion | None,
    cfg: Config,
    *,
    strategy: str = "baseline",
    multiplier: int = 1,
    gate: Gate | None = None,
) -> BacktestRun:
    if not train or not test or train[-1].close >= test[0].close:
        raise ResearchError("formation and evaluation must be chronological and disjoint")
    if model and model.formed_at != train[-1].close:
        raise ResearchError("model formation timestamp mismatch")
    if (strategy == "ridge" and model and gate is None) or (strategy == "baseline" and gate):
        raise ResearchError("strategy and prediction gate disagree")
    cash = cfg.capital_cents
    pos, prior, age = FLAT, train[-1], 0
    history = [model.spread(d) for d in train[:-1]] if model else []
    recent = deque(train[-cfg.lookback :], maxlen=cfg.lookback)
    active = model is not None
    pending = decide(prior, model, history, pos, age, cfg, gate, recent) if active else None
    days = []
    for i, day in enumerate(test):
        if day.close <= prior.close:
            raise ResearchError("non-increasing replay timestamps")
        if not active:
            days.append(
                DayResult(
                    day.close, day.regime, FLAT, None, "cash", 0, 0, 0, 0, 0, 0, 0, cash, cash
                )
            )
            prior = day
            continue
        a, b = (day.quotes[s] for s in model.pair)
        old_a, old_b = (prior.quotes[s].cents for s in model.pair)
        short = -min(0, pos.a * old_a) - min(0, pos.b * old_b)
        elapsed = (day.close.date() - prior.close.date()).days
        borrow = charge(short * elapsed, cfg.annual_borrow_bps * multiplier, 365 * 10000)
        old_value = pos.value(old_a, old_b)
        carried = Position(pos.a * a.split, pos.b * b.split)
        gross = carried.value(a.cents, b.cents) - old_value
        terminal = a.terminal or b.terminal
        boundary = i == len(test) - 1
        event = "hold"
        if terminal or boundary:
            target = FLAT
            event = "terminal_settlement" if terminal else "fold_close"
        elif pending:
            target = Position(pending.target.a * a.split, pending.target.b * b.split)
            event = pending.reason
        else:
            target = carried
        da, db = target.a - carried.a, target.b - carried.b
        enough = (a.terminal or abs(da) * 10000 <= a.volume * cfg.participation_bps) and (
            b.terminal or abs(db) * 10000 <= b.volume * cfg.participation_bps
        )
        blocked_exit = False
        if not enough:
            if boundary or terminal:
                raise ResearchError(f"insufficient liquidity for mandatory close at {day.close}")
            blocked_exit = target == FLAT and carried != FLAT
            target, da, db, event = carried, 0, 0, "liquidity_reject"
        turnover = abs(da) * a.cents + abs(db) * b.cents
        fees = charge(turnover, cfg.fee_bps * multiplier)
        slippage = charge(turnover, cfg.slippage_bps * multiplier)
        cash -= da * a.cents + db * b.cents + fees + slippage + borrow
        pos = target
        exposure = abs(pos.a) * a.cents + abs(pos.b) * b.cents
        days.append(
            DayResult(
                day.close,
                day.regime,
                pos,
                pending,
                event,
                gross,
                fees,
                slippage,
                borrow,
                turnover,
                exposure,
                pos.value(a.cents, b.cents),
                cash,
                cash + pos.value(a.cents, b.cents),
            )
        )
        age = age + 1 if carried != FLAT and pos != FLAT else 0
        prior = day
        recent.append(day)
        if terminal or boundary:
            active, pending = False, None
        elif blocked_exit:
            history.append(model.spread(day))
            pending = Signal(day.close, FLAT, "exit_retry")
        else:
            pending = decide(day, model, history, pos, age, cfg, gate, recent)
    return BacktestRun(strategy, multiplier, days)
