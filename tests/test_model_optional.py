import os

import pytest

from portfolio_manager.desk import build
from portfolio_manager.explanation import facts, ranked_explanation


@pytest.mark.skipif(
    not os.environ.get("PORTFOLIO_TEST_MODEL"),
    reason="set PORTFOLIO_TEST_MODEL to an installed local Ollama model for the opt-in integration",
)
def test_installed_model(case):
    p, m = case
    proposal = build(p, m, m.snapshot, "equal_weight", m.snapshot.as_of)
    result = ranked_explanation(proposal, os.environ["PORTFOLIO_TEST_MODEL"])
    assert sorted(result["sentences"]) == sorted(facts(proposal).values())
