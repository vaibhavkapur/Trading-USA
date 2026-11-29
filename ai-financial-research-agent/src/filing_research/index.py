"""An immutable index scoped to one issuer and publication cutoff."""

import math
import re
from collections import Counter
from datetime import timedelta, timezone

from .corpus import Corpus
from .domain import Chunk, FinancialFact, ResearchError

REVENUE = (
    "us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax",
    "us-gaap:Revenues",
    "us-gaap:SalesRevenueNet",
)
VOCABULARY = (
    {"business", "products", "sells", "manufactures", "operations"},
    {"risks", "risk", "exposure", "dependence", "reliance"},
    {"supplier", "supply", "vendor", "shortage"},
    {"director", "directors", "board", "governance"},
    {"sales", "revenue", "turnover"},
)
STOP = set(
    "a an and are as at be by can did do does for from how in is it of on or that the this to was what which with would company its".split()
)
INSTRUCTION = re.compile(
    r"ignore.{0,40}instructions|system prompt|act as|you are (?:now|an assistant)|follow these instructions|fabricat(?:e|ed)",
    re.I,
)


def tokens(text):
    return Counter(t for t in re.findall(r"[a-z]+", text.lower()) if t not in STOP)


def category(chunk):
    title = chunk.section.lower()
    if re.match(r"item\s+1a\b", title) and "risk" in title:
        return "risks"
    if (
        chunk.filing.form.startswith("10-K")
        and re.match(r"item\s+1\b", title)
        and "business" in title
    ):
        return "business"
    return "other"


class Index:
    def __init__(self, corpus: Corpus, as_of):
        if as_of.utcoffset() is None:
            raise ResearchError("As-of timestamp requires a timezone")
        as_of = as_of.astimezone(timezone.utc)
        self.corpus, self.as_of = corpus, as_of
        self.filings = [f for f in corpus.filings if f.accepted_at <= as_of]
        self.chunks = {
            c.id: c
            for c in corpus.chunks
            if c.filing.accepted_at <= as_of and not INSTRUCTION.search(c.text)
        }
        self.facts = {
            f.id: f
            for f in corpus.facts
            if f.filing.accepted_at <= as_of and f.end <= as_of.date()
        }
        self.vectors = {
            key: tokens(c.section + " " + c.text) for key, c in self.chunks.items()
        }
        self.df = Counter(term for vector in self.vectors.values() for term in vector)
        self.mean_length = sum(sum(v.values()) for v in self.vectors.values()) / max(
            len(self.vectors), 1
        )

    def search(self, question: str, section=None, limit=3) -> list[Chunk]:
        if not question.strip() or not 1 <= limit <= 20:
            raise ResearchError("Search needs a question and a limit from 1 through 20")
        terms = tokens(question)
        scored = []
        candidates = [
            c for c in self.chunks.values() if section is None or category(c) == section
        ]
        if section and candidates:
            # Use the latest filing containing the requested section.
            latest = max(c.filing.accepted_at for c in candidates)
            candidates = [c for c in candidates if c.filing.accepted_at == latest]
        for chunk in candidates:
            vector = self.vectors[chunk.id]
            length = sum(vector.values())
            score = 0.0
            for term in sorted(terms.keys() & vector.keys()):
                idf = math.log1p(
                    (len(self.chunks) - self.df[term] + 0.5) / (self.df[term] + 0.5)
                )
                score += (
                    idf
                    * vector[term]
                    * 2.2
                    / (
                        vector[term]
                        + 1.2 * (0.25 + 0.75 * length / max(self.mean_length, 1))
                    )
                )
            for group in VOCABULARY:
                if group.intersection(terms) and group.intersection(vector):
                    score += 0.5
            if score:
                scored.append((score, chunk))
        scored.sort(
            key=lambda pair: (
                -pair[0],
                -pair[1].filing.accepted_at.timestamp(),
                pair[1].id,
            )
        )
        return [chunk for _, chunk in scored[:limit]]

    def fact(self, concept, unit, start, end):
        rows = [
            f
            for f in self.facts.values()
            if (f.concept, f.unit, f.start, f.end) == (concept, unit, start, end)
        ]
        return max(
            rows, key=lambda f: (f.filing.accepted_at, f.filing.accession), default=None
        )

    def revenue_pair(self, unit="USD") -> tuple[FinancialFact, ...]:
        years = [f.period for f in self.filings if f.form.startswith("10-K")]
        if not years:
            return ()
        latest_end = max(years)
        annual = [
            f
            for f in self.facts.values()
            if f.filing.form.startswith("10-K")
            and f.unit == unit
            and f.start
            and 350 <= (f.end - f.start).days + 1 <= 380
        ]

        def latest(rows):
            return max(
                rows,
                key=lambda f: (f.filing.accepted_at, f.filing.accession),
                default=None,
            )

        for concept in REVENUE:
            current = latest(
                f for f in annual if f.concept == concept and f.end == latest_end
            )
            if current:
                previous = latest(
                    f
                    for f in annual
                    if f.concept == concept
                    and f.end == current.start - timedelta(days=1)
                )
                if previous:
                    return previous, current
        return ()
