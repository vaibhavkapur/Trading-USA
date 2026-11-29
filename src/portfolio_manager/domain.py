"""Version 1 USD paper-portfolio contracts and boundary validation."""

import hashlib
import json
import re
from dataclasses import asdict, dataclass, is_dataclass
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

D = Decimal
VERSION = 1


class Rejected(ValueError):
    """An operator-visible failure that prevents the requested action."""


def require(condition, message):
    if not condition:
        raise Rejected(message)


def canonical(value):
    def encode(item):
        if is_dataclass(item):
            return asdict(item)
        if isinstance(item, Decimal):
            return format(item, "f")
        raise TypeError(type(item).__name__)

    return json.dumps(
        value, default=encode, sort_keys=True, separators=(",", ":"), allow_nan=False
    )


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def utc(value):
    t = datetime.fromisoformat(value)
    require(t.utcoffset() == timedelta(0), "timestamp must be UTC")
    return t


def amount(value):
    try:
        number = D(str(value))
    except InvalidOperation as exc:
        raise Rejected("invalid decimal") from exc
    require(number.is_finite(), "nonfinite value")
    return number


@dataclass(frozen=True)
class Asset:
    cap: Decimal
    lot: Decimal
    risk_budget: Decimal


@dataclass(frozen=True)
class InvestmentPolicy:
    assets: dict[str, Asset]
    cash_target: Decimal
    cash_floor: Decimal
    max_turnover: Decimal
    drift_threshold: Decimal
    shrinkage: Decimal
    cost_bps: Decimal
    approval_ttl_seconds: int
    benchmark: str
    schema_version: int = VERSION

    @classmethod
    def parse(cls, row):
        require(
            isinstance(row, dict) and row["schema_version"] == VERSION,
            "unknown policy schema",
        )
        require(
            isinstance(row["assets"], dict)
            and all(isinstance(a, dict) for a in row["assets"].values()),
            "invalid asset definitions",
        )
        assets = {
            s: Asset(**{k: amount(v) for k, v in a.items()})
            for s, a in sorted(row["assets"].items())
        }
        p = cls(
            assets,
            *(
                amount(row[k])
                for k in (
                    "cash_target",
                    "cash_floor",
                    "max_turnover",
                    "drift_threshold",
                    "shrinkage",
                    "cost_bps",
                )
            ),
            row["approval_ttl_seconds"],
            row["benchmark"],
        )
        require(
            bool(assets)
            and all(
                re.fullmatch(r"[A-Z][A-Z0-9]{0,9}", s) and s != "CASH" for s in assets
            ),
            "invalid asset universe",
        )
        require(
            all(
                0 < a.cap <= 1 and a.lot > 0 and a.risk_budget > 0
                for a in assets.values()
            ),
            "invalid asset limits",
        )
        require(
            sum(a.risk_budget for a in assets.values()) == 1,
            "risk budgets must sum to one",
        )
        require(
            0 <= p.cash_floor <= p.cash_target < 1
            and sum(a.cap for a in assets.values()) >= 1 - p.cash_target,
            "infeasible cash or caps",
        )
        require(
            all(0 <= x <= 1 for x in (p.max_turnover, p.drift_threshold, p.shrinkage))
            and 0 <= p.cost_bps < 10000,
            "invalid policy limits",
        )
        require(
            type(p.approval_ttl_seconds) is int
            and p.approval_ttl_seconds > 0
            and p.benchmark == "equal_weight",
            "invalid expiry or benchmark",
        )
        return p


def quotes(row, symbols):
    require(set(row) == set(symbols), "missing or unexpected quote")
    prices = {s: amount(row[s]) for s in symbols}
    require(
        all(p > 0 and p == p.quantize(D(".01")) for p in prices.values()),
        "quotes must be positive USD cents",
    )
    return prices


@dataclass(frozen=True)
class PortfolioSnapshot:
    as_of: str
    cash: Decimal
    positions: dict[str, Decimal]
    prices: dict[str, Decimal]
    schema_version: int = VERSION

    @property
    def nav(self):
        return self.cash + sum(q * self.prices[s] for s, q in self.positions.items())

    def weights(self):
        nav = self.nav
        return {s: q * self.prices[s] / nav for s, q in self.positions.items()} | {
            "CASH": self.cash / nav
        }

    @classmethod
    def parse(cls, row, policy):
        utc(row["as_of"])
        require(
            set(row["positions"]) == set(policy.assets),
            "positions outside universe or missing",
        )
        snap = cls(
            row["as_of"],
            amount(row["cash"]),
            {s: amount(row["positions"][s]) for s in policy.assets},
            quotes(row["prices"], policy.assets),
        )
        require(
            all(
                q >= 0 and q % policy.assets[s].lot == 0
                for s, q in snap.positions.items()
            ),
            "invalid position quantity",
        )
        require(snap.cash >= 0 and snap.nav > 0, "invalid account value")
        return snap


@dataclass(frozen=True)
class Market:
    history: tuple[tuple[str, dict[str, Decimal]], ...]
    snapshot: PortfolioSnapshot
    source_hash: str


def load_inputs(policy_path: Path, market_path: Path):
    policy = InvestmentPolicy.parse(json.loads(policy_path.read_text()))
    raw = json.loads(market_path.read_text())
    require(
        raw["schema_version"] == VERSION and raw["source"] == "synthetic-v1",
        "unknown market schema or source",
    )
    snap = PortfolioSnapshot.parse(raw["snapshot"], policy)
    rows = tuple((r["at"], quotes(r["prices"], policy.assets)) for r in raw["history"])
    times = [utc(t) for t, _ in rows]
    require(
        len(times) >= 3 and times == sorted(set(times)) and times[-1] < utc(snap.as_of),
        "invalid history chronology",
    )
    return policy, Market(rows, snap, digest(raw))
