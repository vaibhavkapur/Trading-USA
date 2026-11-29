from dataclasses import replace

import numpy as np
import pytest

from portfolio_manager.domain import D, Rejected
from portfolio_manager.optimizer import (
    METHODS,
    allocate,
    estimate,
    risk_budget_reference,
)


@pytest.mark.parametrize("method", METHODS)
@pytest.mark.parametrize("shrink", ["0", "0.3", "1"])
def test_policy_invariants(case, method, shrink):
    policy, m = case
    policy = replace(policy, shrinkage=D(shrink))
    t = allocate(estimate(m, policy), policy, m.snapshot, method)
    assert sum(t.weights.values()) == 1
    assert t.weights["CASH"] >= policy.cash_floor
    assert all(0 <= t.weights[s] <= a.cap for s, a in policy.assets.items())
    assert sum(
        abs(w - m.snapshot.weights()[s]) for s, w in t.weights.items()
    ) / 2 <= policy.max_turnover + D("1e-8")


def test_flat_singular_history(case):
    p, m = case
    m = replace(m, history=tuple((t, m.history[0][1]) for t, _ in m.history))
    for method in METHODS:
        assert allocate(estimate(m, p), p, m.snapshot, method).annual_volatility > 0


def test_reference_risk_contributions():
    cov = np.array([[0.1, -0.02], [-0.02, 0.3]])
    b = np.array([0.3, 0.7])
    w = risk_budget_reference(cov, b)
    np.testing.assert_allclose(w * (cov @ w) / (w @ cov @ w), b)


def test_turnover_can_make_problem_infeasible(case):
    p, m = case
    p = replace(p, max_turnover=D("0"))
    with pytest.raises(Rejected, match="infeasible"):
        allocate(estimate(m, p), p, m.snapshot, "equal_weight")


def test_seeded_portfolios_respect_constraints(case):
    from random import Random

    rng = Random(15)
    policy, market = case
    p = replace(policy, cash_floor=policy.cash_target, max_turnover=D("0.9"))
    data = estimate(market, p)
    for _ in range(12):
        snap = replace(
            market.snapshot,
            positions={s: D(rng.randint(10, 60)) for s in p.assets},
            cash=D(rng.randint(500, 1000)),
        )
        result = {method: allocate(data, p, snap, method) for method in METHODS}
        for t in result.values():
            assert sum(t.weights.values()) == 1 and t.weights["CASH"] == p.cash_target
            assert all(0 <= t.weights[s] <= a.cap for s, a in p.assets.items())
            assert (
                sum(abs(w - snap.weights()[s]) for s, w in t.weights.items()) / 2
                <= p.max_turnover
            )
        assert (
            result["minimum_variance"].annual_volatility
            <= result["equal_weight"].annual_volatility
        )
