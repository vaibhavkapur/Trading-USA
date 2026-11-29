import json
from dataclasses import replace
from decimal import Decimal

import pytest
from conftest import ROOT

from tca.costs import analyze
from tca.domain import Side


def test_golden_components_and_bases(replay):
    expected = json.loads((ROOT / "fixtures/expected.json").read_text())
    costs = analyze(replay).orders
    assert {c.order_id for c in costs} == set(expected["orders"])
    for c in costs:
        for field, value in zip(expected["columns"], expected["orders"][c.order_id], strict=True):
            assert getattr(c, field) == (Decimal(value) if value is not None else None)
    buy = costs[0]
    assert buy.arrival_slippage_bps == 8  # executed shares at arrival, excluding fees
    assert buy.shortfall_bps == Decimal("10.8")  # all requested shares at arrival
    assert costs[1].vwap_deviation_bps == Decimal("2.797762")


@pytest.mark.parametrize("offset", ["-0.1", "0", "0.234567"])
def test_side_reversal_and_fee_rebates(replay, offset):
    parent = replay.orders[0]
    replay.orders = [parent]
    replay.fills = [
        replace(f, price=f.price + Decimal(offset), fee=Decimal("-0.1"))
        for f in replay.fills
        if f.order_id == parent.order_id
    ]
    buy = analyze(replay).orders[0]
    replay.orders = [replace(parent, side=Side.SELL)]
    sell = analyze(replay).orders[0]
    assert sell.arrival_cost_usd == -buy.arrival_cost_usd
    assert sell.opportunity_usd == -buy.opportunity_usd
    assert sell.vwap_cost_usd == -buy.vwap_cost_usd
    assert sell.shortfall_usd + buy.shortfall_usd == buy.fees_usd + sell.fees_usd


def test_unfilled_order_and_missing_horizon(replay):
    replay.fills = []
    c = analyze(replay).orders[0]
    assert c.shortfall_usd == 20 and c.arrival_slippage_bps is None
    replay.quotes = [q for q in replay.quotes if q.ts != c.horizon]
    c = analyze(replay).orders[0]
    assert c.opportunity_usd is None and c.shortfall_usd is None
    assert c.fees_usd == c.arrival_cost_usd == 0
