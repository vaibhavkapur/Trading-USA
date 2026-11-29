"""Version 1 research contracts. Money and weights are integers in named units."""

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone

SCHEMA = 1


class ResearchError(ValueError):
    """An input, integrity, policy or state error that can be shown to the operator."""


def require(condition, message):
    if not condition:
        raise ResearchError(message)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def utc(value):
    require(
        isinstance(value, str) and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", value),
        "expected a UTC timestamp",
    )
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise ResearchError("invalid UTC date") from exc


def identifier(value):
    require(
        isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", value),
        "invalid ticket ID",
    )
    return value


@dataclass(frozen=True)
class ExperimentSpec:
    template: str = "sales-growth-hold-v1"
    allocation_bps: int = 2500
    fee_bps: int = 10
    capital_cents: int = 1000000

    def __post_init__(self):
        require(self.template == "sales-growth-hold-v1", "unknown strategy template")
        for value, low, high in [
            (self.allocation_bps, 1, 9900),
            (self.fee_bps, 0, 100),
            (self.capital_cents, 1, 10000000000),
        ]:
            require(type(value) is int and low <= value <= high, "invalid experiment parameter")


@dataclass(frozen=True)
class ResearchTicket:
    ticket_id: str
    brief: str
    as_of: str
    evaluate_through: str
    spec: ExperimentSpec

    def __post_init__(self):
        identifier(self.ticket_id)
        require(
            isinstance(self.brief, str) and 0 < len(self.brief.strip()) <= 1000,
            "brief must be 1–1000 characters",
        )
        require(utc(self.as_of) < utc(self.evaluate_through), "evaluation must follow research cutoff")


@dataclass(frozen=True)
class EvidenceArtifact:
    source: str
    locator: str
    available_at: str
    entitlement: str
    kind: str
    facts: dict
    quoted_text: str = ""

    @property
    def citation(self):
        return digest(asdict(self))


@dataclass(frozen=True)
class Hypothesis:
    statement: str
    citations: list
    eligible: bool


@dataclass(frozen=True)
class DatasetManifest:
    source: str
    version: str
    entitlement: str
    sha256: str
    sessions: list


@dataclass(frozen=True)
class RunManifest:
    engine: str
    engine_sha256: str
    schema_version: int
    seed: int
    spec: dict
    hypothesis_sha256: str
    dataset: dict
    ledger: list
    net_pnl_cents: int


@dataclass(frozen=True)
class RiskReview:
    reviewer: str
    checks: dict
    measurements: dict

    @property
    def passed(self):
        return bool(self.checks) and all(v is True for v in self.checks.values())


@dataclass(frozen=True)
class DecisionRecord:
    outcome: str
    authority: str
    reviewer: str
    rationale: str


@dataclass(frozen=True)
class AgentTrace:
    agent: str
    stage: str
    inputs: list
    output_sha256: str
