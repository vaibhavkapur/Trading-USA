from datetime import timedelta
from dataclasses import replace
from decimal import Decimal

import pytest

from filing_research.corpus import load_snapshot, DATA
from filing_research.domain import utc
from filing_research.index import Index


@pytest.fixture
def corpus():
    return load_snapshot(DATA / "meridian.json")


def test_as_of_boundary_for_each_filing(corpus):
    for filing in corpus.filings:
        before = Index(corpus, filing.accepted_at - timedelta(microseconds=1))
        assert filing not in before.filings
        assert all(
            e.filing != filing
            for e in [*before.chunks.values(), *before.facts.values()]
        )
        assert filing in Index(corpus, filing.accepted_at).filings


@pytest.mark.parametrize(
    "cutoff,amount",
    [("2024-06-04T14:04:59Z", 120000000), ("2024-06-04T14:05:00Z", 118000000)],
)
def test_comparisons(corpus, cutoff, amount):
    index = Index(corpus, utc(cutoff))
    prior, current = index.revenue_pair()
    assert current.value == Decimal(amount)
    assert index.fact(current.concept, "USD", current.start, current.end) == current
    assert prior.value == Decimal("100000000") and not index.revenue_pair("EUR")


def test_hybrid_and_abstention(corpus):
    index = Index(corpus, utc("2024-04-01T00:00:00Z"))
    assert "single glass supplier" in index.search("vendor")[0].text
    assert "resigned" in index.search("governance")[0].text
    assert not index.search("satellites")
    assert all("Ignore" not in c.text for c in index.chunks.values())


def test_mismatched_period_or_unit_cannot_compare(corpus):
    prior, current = Index(corpus, utc("2024-03-01T00:00:00Z")).revenue_pair()
    for altered in (
        replace(prior, unit="EUR"),
        replace(prior, start=prior.end - timedelta(days=89)),
        replace(prior, end=prior.end - timedelta(days=2)),
    ):
        index = Index(
            replace(corpus, facts=(altered, current)), utc("2024-03-01T00:00:00Z")
        )
        assert index.revenue_pair() == ()
