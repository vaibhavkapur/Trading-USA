from dataclasses import dataclass
from datetime import datetime
from itertools import combinations
from math import isfinite
from statistics import fmean, pstdev

import numpy as np
from statsmodels.tsa.stattools import coint

from .config import Config
from .data import ResearchError, Session, snapshot

Pair = tuple[str, str]


@dataclass(frozen=True)
class PairCandidate:
    pair: Pair
    decision: str
    correlation: float | None = None
    eg_pvalue: float | None = None
    adjusted_pvalue: float | None = None
    intercept: float | None = None
    hedge: float | None = None


@dataclass(frozen=True)
class ModelVersion:
    pair: Pair
    formed_at: datetime
    intercept: float
    hedge: float
    version: str = "ols-levels-v1"

    def spread(self, session: Session) -> float:
        a, b = (session.quotes[s].adjusted for s in self.pair)
        return a - self.intercept - self.hedge * b


def screen(train: list[Session], cfg: Config) -> tuple[list[PairCandidate], ModelVersion | None]:
    if len(train) != cfg.formation:
        raise ResearchError("expected one complete formation window")
    pairs = list(combinations(snapshot(train[-1]).symbols, 2))
    candidates = []
    for pair in pairs:
        if any(any(s not in day.quotes for s in pair) for day in train):
            candidates.append(PairCandidate(pair, "insufficient_history"))
            continue
        y, x = np.array([[row.quotes[s].adjusted for row in train] for s in pair])
        rx, ry = np.diff(x) / x[:-1], np.diff(y) / y[:-1]
        if min(np.std(rx), np.std(ry)) < 1e-10:
            candidates.append(PairCandidate(pair, "degenerate_returns"))
            continue
        corr = float(np.corrcoef(rx, ry)[0, 1])
        if corr < cfg.min_correlation:
            candidates.append(PairCandidate(pair, "low_correlation", corr))
            continue
        hedge, intercept = np.polyfit(x, y, 1)
        if hedge <= 0 or np.std(y - hedge * x) < 1e-6:
            candidates.append(PairCandidate(pair, "unusable_hedge", corr))
            continue
        # Full snapshot family, including pairs that failed the cheaper screen.
        stat, p, _ = coint(y, x, trend="c", maxlag=1, autolag=None)
        if not (isfinite(p) and isfinite(stat)):
            candidates.append(PairCandidate(pair, "degenerate_test", corr))
            continue
        adjusted = min(1.0, float(p) * len(pairs))
        decision = "accepted" if adjusted <= cfg.family_alpha else "failed_cointegration"
        candidates.append(
            PairCandidate(pair, decision, corr, float(p), adjusted, float(intercept), float(hedge))
        )
    accepted = [c for c in candidates if c.decision == "accepted"]
    if not accepted:
        return candidates, None
    best = min(accepted, key=lambda c: (c.eg_pvalue, c.pair))
    return candidates, ModelVersion(best.pair, train[-1].close, best.intercept, best.hedge)


def zscore(spread: float, prior: list[float], lookback: int) -> float | None:
    window = prior[-lookback:]
    if len(window) < lookback:
        return None
    scale = pstdev(window)
    return (spread - fmean(window)) / scale if scale > 1e-8 else None
