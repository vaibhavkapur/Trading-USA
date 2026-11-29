"""Read an optional, user-entitled local snapshot of GAAP quarterly revenue estimates."""

import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Optional

from .domain import VERSION, DataError, EarningsEvent, number, utc


@dataclass(frozen=True)
class Estimate:
    ticker: str
    period: str
    as_of: datetime
    value: Decimal
    provider: str


def load_estimates(path: Optional[Path]):
    if path is None:
        return ()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data["schema_version"] != VERSION or data["entitled"] is not True:
            raise DataError("expected version 1 and explicit local entitlement")
        seen = set()
        result = []
        for row in data["estimates"]:
            if (row["metric"], row["basis"], row["unit"]) != ("revenue", "GAAP", "USD"):
                raise DataError("expected GAAP revenue in USD")
            est = Estimate(
                row["ticker"],
                row["period"],
                utc(row["as_of"]),
                number(row["value"]),
                row["provider"],
            )
            key = est.ticker, est.period, est.as_of
            if key in seen or not est.provider.strip():
                raise DataError("ambiguous estimate or missing provider")
            seen.add(key)
            result.append(est)
        return tuple(result)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise DataError(f"invalid consensus file: {exc}") from exc


def consensus(estimates, ticker: str, release: EarningsEvent, actual):
    eligible = [
        e
        for e in estimates
        if (e.ticker, e.period) == (ticker, str(release.period)) and e.as_of < release.filed_at
    ]
    if not eligible:
        return {"status": "unavailable", "reason": "No eligible pre-release estimate"}
    latest = max(eligible, key=lambda e: e.as_of)
    return {
        "status": "available",
        "metric": "revenue",
        "basis": "GAAP",
        "unit": "USD",
        "estimate": latest,
        "actual_minus_estimate": actual.value - latest.value if actual else None,
        "sources": actual.sources if actual else (),
    }
