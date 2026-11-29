import json
from pathlib import Path

import pytest

from portfolio_manager.domain import InvestmentPolicy, Rejected, load_inputs

ROOT = Path(__file__).resolve().parents[1]


def test_fixture_values():
    policy, market = load_inputs(
        ROOT / "config/policy.json", ROOT / "fixtures/market.json"
    )
    assert market.snapshot.nav == 10728
    assert sum(market.snapshot.weights().values()) == 1
    assert policy.benchmark == "equal_weight"


def test_impossible_cash_sleeve():
    raw = json.loads((ROOT / "config/policy.json").read_text())
    raw["cash_floor"] = "0.9"
    with pytest.raises(Rejected, match="infeasible"):
        InvestmentPolicy.parse(raw)
