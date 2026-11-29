from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from statarb.config import load_config
from statarb.data import Quote, ResearchError, Session
from statarb.model import ModelVersion
from statarb.replay import FLAT, Position, replay

ROOT = Path(__file__).resolve().parents[1]


def example():
    cfg = replace(
        load_config(ROOT / "config/demo.json"),
        lookback=3,
        budget_cents=120000,
        participation_bps=10000,
        max_hold=2,
    )
    start = datetime(2024, 1, 1, 21, tzinfo=timezone.utc)
    days = []
    for i, a in enumerate([100, 101, 99, 96, 95, 97, 99, 98]):
        factor = 2 if i >= 5 else 1
        days.append(
            Session(
                start + timedelta(days=i),
                "fast",
                {
                    "A": Quote(a * 100, 1000, 1, 1, False),
                    "B": Quote(10000 // factor, 1000, 2 if i == 5 else 1, factor, False),
                },
            )
        )
    return cfg, days[:4], days[4:], ModelVersion(("A", "B"), days[3].close, 0, 1)


def test_next_close_ledger_split_borrow_and_round_trip():
    cfg, train, test, model = example()
    run = replay(train, test, model, cfg)
    opening, split, exit_day = run.days[:3]
    assert opening.signal.as_of == train[-1].close
    assert opening.event == "entry" and opening.gross_pnl_cents == 0
    assert opening.position == Position(6, -6)
    assert opening.net_exposure_cents == -3000
    assert split.gross_pnl_cents == 1200
    assert split.borrow_cents == 5
    assert exit_day.position == FLAT
    assert sum(d.turnover_cents for d in run.days) > 200000
    assert sum(d.net_pnl_cents for d in run.days) < sum(d.gross_pnl_cents for d in run.days)
    expensive = replay(train, test, model, cfg, multiplier=3)
    assert sum(d.net_pnl_cents for d in expensive.days) < sum(d.net_pnl_cents for d in run.days)


def test_atomic_liquidity_and_terminal_settlement():
    cfg, train, test, model = example()
    illiquid = replace(
        test[0], quotes={**test[0].quotes, "A": replace(test[0].quotes["A"], volume=0)}
    )
    assert replay(train, [illiquid, *test[1:]], model, cfg).days[0].event == "liquidity_reject"
    terminal = replace(
        test[1],
        quotes={**test[1].quotes, "B": replace(test[1].quotes["B"], terminal=True, volume=0)},
    )
    run = replay(train, [test[0], terminal, *test[2:]], model, cfg)
    assert run.days[1].event == "terminal_settlement" and run.days[1].position == FLAT
    assert run.days[2].event == "cash"
    bad = replace(
        terminal, quotes={**terminal.quotes, "A": replace(terminal.quotes["A"], volume=0)}
    )
    with pytest.raises(ResearchError, match="mandatory close"):
        replay(train, [test[0], bad], model, cfg)


def test_reject_overlap():
    cfg, train, test, model = example()
    with pytest.raises(ResearchError, match="disjoint"):
        replay(train, train[-1:] + test, model, cfg)


@pytest.mark.parametrize("cost", [0, 1, 3, 7])
def test_daily_equity_conservation(cost):
    cfg, train, test, model = example()
    run = replay(train, test, model, cfg, multiplier=cost)
    equity = cfg.capital_cents
    for day in run.days:
        equity += day.net_pnl_cents
        assert equity == day.equity_cents == day.cash_cents + day.net_exposure_cents
    assert run.days[-1].position == FLAT


def test_rejected_exit_retries_both_legs():
    cfg, train, test, model = example()
    cfg = replace(cfg, max_hold=1)
    blocked = replace(
        test[1], quotes={**test[1].quotes, "A": replace(test[1].quotes["A"], volume=0)}
    )
    run = replay(train, [test[0], blocked, *test[2:]], model, cfg)
    assert run.days[1].signal.reason == "max_hold"
    assert run.days[1].event == "liquidity_reject"
    assert run.days[1].position == Position(6, -12)
    assert run.days[2].event == "exit_retry" and run.days[2].position == FLAT


def test_size_uses_trailing_liquidity():
    cfg, train, test, model = example()
    reduced = replace(train[-2].quotes["B"], volume=2)
    train[-2] = replace(train[-2], quotes={**train[-2].quotes, "B": reduced})
    run = replay(train, test, model, cfg)
    assert run.days[0].position == Position(2, -2)
