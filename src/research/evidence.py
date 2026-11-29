"""Read-only, pinned sources and deterministic agents. Free text has no tool access."""

import json
from dataclasses import asdict
from hashlib import sha256
from importlib import resources
from typing import Protocol

from .domain import (
    DatasetManifest,
    EvidenceArtifact,
    Hypothesis,
    ResearchError,
    ResearchTicket,
    digest,
    require,
    utc,
)

PINS = {
    "filings.json": "7fdfd4419511162eefe3a6ffb81d2b88f4fac24fc22272aa638a1144705ddca2",
    "policy.json": "1f9ad88db0786eb95e578321ab65c505c3b2b00520b8b8248414b5e455582394",
    "prices.json": "efa23cdca27ea04af3e8f988ec6f75b80d209e144f37d95a7f7926af238e98c6",
}


def asset(name):
    require(name in PINS, "source outside fixture catalog")
    try:
        data = resources.files("research.assets").joinpath(name).read_bytes()
    except OSError as exc:
        raise ResearchError("fixture unavailable: " + name) from exc
    require(sha256(data).hexdigest() == PINS[name], "fixture integrity check failed")
    value = json.loads(data)
    require(value["schema_version"] == 1, "unsupported fixture version")
    return value


class EvidenceAgent(Protocol):
    def retrieve(self, ticket: ResearchTicket) -> EvidenceArtifact: ...


class FilingAgent:
    def retrieve(self, ticket: ResearchTicket) -> EvidenceArtifact:
        records = [
            EvidenceArtifact(**r)
            for r in asset("filings.json")["records"]
            if r["facts"]["symbol"] == "AAPL" and utc(r["available_at"]) <= utc(ticket.as_of)
        ]
        require(bool(records), "no filing available at research cutoff")
        return max(records, key=lambda e: e.available_at)


class MarketAgent:
    def retrieve(self, ticket: ResearchTicket) -> EvidenceArtifact:
        source = asset("prices.json")
        eligible = [b for b in source["bars"] if utc(b["close_at"]) <= utc(ticket.as_of)]
        require(bool(eligible), "no closed price observation at research cutoff")
        bar = max(eligible, key=lambda b: b["close_at"])
        return EvidenceArtifact(
            source["source"],
            bar["session"],
            bar["close_at"],
            source["entitlement"],
            "reference-close",
            {"symbol": source["symbol"], "close_cents": bar["close_cents"]},
        )


AGENTS: tuple[EvidenceAgent, ...] = (FilingAgent(), MarketAgent())


def retrieve(ticket):
    return {e.citation: asdict(e) for e in (a.retrieve(ticket) for a in AGENTS)}


def propose(evidence):
    by_kind = {v["kind"]: (key, v) for key, v in evidence.items()}
    require(set(by_kind) == {"annual-sales", "reference-close"}, "missing required evidence")
    filing_id, filing = by_kind["annual-sales"]
    market_id, _ = by_kind["reference-close"]
    facts = filing["facts"]
    return Hypothesis(
        "A long AAPL position after reported year-over-year sales growth will earn positive net P&L over the specified replay.",
        [filing_id, market_id],
        facts["sales_usd_millions"] > facts["prior_sales_usd_millions"],
    )


def validate_citations(ticket, evidence, hypothesis):
    require(evidence == retrieve(ticket), "evidence does not resolve to pinned sources")
    require(hypothesis == propose(evidence), "unsupported hypothesis or fabricated citation")


def replay_dataset(ticket):
    source = asset("prices.json")
    policy = asset("policy.json")
    require(
        ticket.evaluate_through <= source["bars"][-1]["close_at"], "evaluation exceeds fixture coverage"
    )
    bars = [
        b
        for b in source["bars"]
        if ticket.as_of < b["open_at"] and b["close_at"] <= ticket.evaluate_through
    ]
    if not bars:
        raise ResearchError("no complete post-cutoff sessions")
    selected = {b["session"] for b in bars}
    sessions = [s for s in policy["sessions"] if s in selected]
    manifest = DatasetManifest(
        source["source"], "synthetic-aapl-usd-v1", source["entitlement"], digest(bars), sessions
    )
    return manifest, bars
