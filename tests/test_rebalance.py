from dataclasses import replace

import pytest

from portfolio_manager.domain import D, Rejected
from portfolio_manager.optimizer import METHODS, allocate, estimate
from portfolio_manager.rebalance import Order, fee, monitor, orders_for, project


@pytest.mark.parametrize("method", METHODS)
def test_lot_accounting(case, method):
    p, m = case
    t = allocate(estimate(m, p), p, m.snapshot, method)
    orders = orders_for(m.snapshot, t, p)
    result = project(m.snapshot, orders, p)
    assert orders and result.snapshot.nav == m.snapshot.nav - result.total_fees
    assert result.snapshot.cash / result.snapshot.nav >= p.cash_floor
    assert all(o.quantity % p.assets[o.symbol].lot == 0 for o in orders)
    assert not monitor(result.snapshot, t, p).triggered
    assert not orders_for(result.snapshot, t, p)


@pytest.mark.parametrize(
    "symbol,qty,reason",
    [
        ("EQTY", "0.1", "lot size"),
        ("REAL", "-41", "short position"),
        ("REAL", "35", "cash floor"),
        ("BOND", "37", "cash floor"),
    ],
)
def test_gate_refusals(case, symbol, qty, reason):
    p, m = case
    price = m.snapshot.prices[symbol]
    order = Order(symbol, D(qty), price, fee(D(qty), price, p))
    with pytest.raises(Rejected, match=reason):
        project(m.snapshot, (order,), p)


def test_missing_quote(case, tmp_path):
    import json
    from pathlib import Path

    from portfolio_manager.domain import load_inputs

    root = Path(__file__).resolve().parents[1]
    data = json.loads((root / "fixtures/market.json").read_text())
    del data["history"][0]["prices"]["EQTY"]
    f = tmp_path / "market.json"
    f.write_text(json.dumps(data))
    with pytest.raises(Rejected, match="quote"):
        load_inputs(root / "config/policy.json", f)


def test_shock_crosses_benchmark_threshold(case):
    p, m = case
    before = replace(m.snapshot, prices=m.history[-1][1])
    benchmark = allocate(estimate(m, p), p, before, "equal_weight")
    assert not monitor(before, benchmark, p).triggered
    assert monitor(m.snapshot, benchmark, p).triggered


def test_rounded_cap_and_turnover_checked_independently(case):
    p, m = case
    q = D("-2")
    px = m.snapshot.prices["EQTY"]
    orders = (Order("EQTY", q, px, fee(q, px, p)),)
    with pytest.raises(Rejected, match="turnover"):
        project(m.snapshot, orders, replace(p, max_turnover=D(".01")))
    assets = p.assets | {"REAL": replace(p.assets["REAL"], cap=D(".2"))}
    with pytest.raises(Rejected, match="asset cap"):
        project(m.snapshot, orders, replace(p, assets=assets))
