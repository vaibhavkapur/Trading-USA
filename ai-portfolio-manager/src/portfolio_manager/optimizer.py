"""Constrained long-only targets for a fixed risky sleeve."""

from dataclasses import dataclass

import numpy as np
from scipy.optimize import LinearConstraint, linprog, minimize

from .domain import D, InvestmentPolicy, Market, PortfolioSnapshot, Rejected, require

METHODS = ("equal_weight", "minimum_variance", "risk_budget")
RETURN_ASSUMPTION = (
    "Zero expected excess returns. Historical returns estimate covariance only."
)


@dataclass(frozen=True)
class OptimizerInput:
    symbols: tuple[str, ...]
    covariance: np.ndarray
    observations: int
    expected_return_assumption: str = RETURN_ASSUMPTION


@dataclass(frozen=True)
class AllocationTarget:
    method: str
    weights: dict[str, D]
    annual_volatility: D
    expected_return_assumption: str
    schema_version: int = 1


def estimate(market: Market, policy: InvestmentPolicy):
    symbols = tuple(policy.assets)
    prices = np.array([[float(row[s]) for s in symbols] for _, row in market.history])
    returns = prices[1:] / prices[:-1] - 1
    sample = np.atleast_2d(np.cov(returns.T)) * 252
    shrink = float(policy.shrinkage)
    cov = (1 - shrink) * sample + shrink * np.diag(np.diag(sample))
    cov += np.eye(len(symbols)) * max(1e-10, np.max(np.diag(cov)) * 1e-8)
    require(np.all(np.isfinite(cov)), "invalid estimated covariance")
    return OptimizerInput(symbols, cov, len(returns))


def risk_budget_reference(cov, budget):
    # Positive minimizer of x'C x / 2 - sum(b_i log x_i).
    x = 1 / np.sqrt(np.diag(cov))
    for _ in range(5000):
        for i in range(len(x)):
            other = cov[i] @ x - cov[i, i] * x[i]
            root = np.hypot(other, 2 * np.sqrt(cov[i, i] * budget[i]))
            x[i] = (
                2 * budget[i] / (root + other)
                if other >= 0
                else (root - other) / (2 * cov[i, i])
            )
        if np.max(np.abs(x * (cov @ x) - budget)) < 1e-9:
            return x / np.sum(x)
    raise Rejected("risk-budget iteration did not converge")


def allocate(
    data: OptimizerInput, policy: InvestmentPolicy, snap: PortfolioSnapshot, method: str
):
    require(method in METHODS, "unknown allocation method")
    symbols = data.symbols
    n = len(symbols)
    current = snap.weights()
    w0 = np.array([float(current[s]) for s in symbols])
    total = float(1 - policy.cash_target)
    limit = float(policy.max_turnover)
    caps = [float(policy.assets[s].cap) for s in symbols]
    # Variables are risky weights and auxiliary buys. Both buys and sells must
    # fit the one-way turnover limit, including the balancing cash flow.
    eye = np.eye(n)
    ones = np.ones(n)
    zeros = np.zeros(n)
    a = np.vstack([np.hstack([eye, -eye]), np.r_[zeros, ones], np.r_[-ones, ones]])
    b = np.r_[w0, limit, limit - w0.sum()]
    eq = np.r_[ones, zeros][None, :]
    bounds = [(0, c) for c in caps] + [(0, limit)] * n
    feasible = linprog(
        np.r_[zeros, ones],
        A_ub=a,
        b_ub=b,
        A_eq=eq,
        b_eq=[total],
        bounds=bounds,
        method="highs",
    )
    require(feasible.success, "infeasible cash, caps or turnover from current holdings")
    cov = data.covariance / np.max(np.diag(data.covariance))
    if method == "minimum_variance":

        def objective(x):
            w = x[:n]
            return w @ cov @ w / 2, np.r_[cov @ w, zeros]
    else:
        ref = (
            ones / n
            if method == "equal_weight"
            else risk_budget_reference(
                cov, np.array([float(policy.assets[s].risk_budget) for s in symbols])
            )
        )

        def objective(x):
            diff = x[:n] - total * ref
            return diff @ diff / 2, np.r_[diff, zeros]

    result = minimize(
        objective,
        feasible.x,
        jac=True,
        method="SLSQP",
        bounds=bounds,
        constraints=[
            LinearConstraint(a, -np.inf, b),
            LinearConstraint(eq, total, total),
        ],
        options={"ftol": 1e-13, "maxiter": 500},
    )
    require(result.success, f"optimization failed: {result.message}")
    w = result.x[:n]
    tol = 1e-8
    require(
        np.isfinite(w).all()
        and abs(w.sum() - total) < tol
        and np.all(w >= -tol)
        and np.all(w <= np.array(caps) + tol)
        and max(np.maximum(w - w0, 0).sum(), np.maximum(w0 - w, 0).sum())
        <= limit + tol,
        "optimizer constraint residual",
    )
    weights = {
        s: min(policy.assets[s].cap, D(f"{max(0, value):.10f}"))
        for s, value in zip(symbols, w)
    }
    # Return the exact declared cash sleeve after decimal serialization. Prefer
    # closing an existing drift when absorbing sub-basis-point solver residuals.
    residual = 1 - policy.cash_target - sum(weights.values())
    for s in sorted(
        symbols, key=lambda s: (current[s] - weights[s]) * residual, reverse=True
    ):
        adjustment = (
            min(residual, policy.assets[s].cap - weights[s])
            if residual > 0
            else max(residual, -weights[s])
        )
        weights[s] += adjustment
        residual -= adjustment
        if not residual:
            break
    weights["CASH"] = policy.cash_target
    return AllocationTarget(
        method,
        weights,
        D(f"{np.sqrt(w @ data.covariance @ w):.10f}"),
        data.expected_return_assumption,
    )
