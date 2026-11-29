"""Equal-weight, one-contract-one-observation calibration."""

import math
from collections import Counter

from .domain import Policy, Record
from .observations import MarketView


class CalibrationBucket(Record):
    lower: float
    upper: float
    count: int
    mean_probability: float | None
    observed_frequency: float | None


class Evaluation(Record):
    contracts: int
    determinate: int
    scored: int
    catalog_coverage: float
    determinate_coverage: float | None
    brier_score: float | None
    log_loss: float | None
    bins: list[CalibrationBucket]
    disposition: dict[str, str]
    exclusions: dict[str, int]


def evaluate(views: list[MarketView], policy: Policy) -> Evaluation:
    groups = [[] for _ in range(policy.bin_count)]
    disposition = {}
    brier, losses = [], []
    determinate = 0
    for view in views:
        f = view.forecast
        outcome = view.resolution.outcome if view.resolution else "unresolved"
        if outcome in ("yes", "no"):
            determinate += 1
            reason = next(iter(f.warnings), "scored")
        else:
            reason = outcome
        disposition[view.contract.ticker] = reason
        if reason != "scored":
            continue
        probability = f.yes_mid
        assert probability is not None
        y = int(outcome == "yes")
        brier.append(float((probability - y) ** 2))
        likelihood = probability if y else 1 - probability
        losses.append(-math.log(max(float(likelihood), policy.log_loss_epsilon)))
        idx = min(int(probability * policy.bin_count), policy.bin_count - 1)
        groups[idx].append((probability, y))
    bins = []
    for i, group in enumerate(groups):
        n = len(group)
        bins.append(
            CalibrationBucket(
                lower=i / policy.bin_count,
                upper=(i + 1) / policy.bin_count,
                count=n,
                mean_probability=float(sum(p for p, _ in group) / n) if n else None,
                observed_frequency=sum(y for _, y in group) / n if n else None,
            )
        )
    scored = len(brier)
    return Evaluation(
        contracts=len(views),
        determinate=determinate,
        scored=scored,
        catalog_coverage=scored / len(views),
        determinate_coverage=scored / determinate if determinate else None,
        brier_score=math.fsum(brier) / scored if scored else None,
        log_loss=math.fsum(losses) / scored if scored else None,
        bins=bins,
        disposition=disposition,
        exclusions=dict(Counter(v for v in disposition.values() if v != "scored")),
    )
