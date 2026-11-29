from pathlib import Path

import pytest

from portfolio_manager.domain import load_inputs

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def case():
    return load_inputs(ROOT / "config/policy.json", ROOT / "fixtures/market.json")
