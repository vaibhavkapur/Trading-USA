import json
from dataclasses import replace
from decimal import Decimal

import pytest

from filing_research.corpus import DATA, load_snapshot, parse_snapshot, passages
from filing_research.domain import ResearchError


def test_forms_units_and_identity():
    data = load_snapshot(DATA / "meridian.json")
    assert {f.form for f in data.filings} == {"10-K", "10-Q", "8-K", "10-K/A"}
    amendment = next(f for f in data.facts if f.filing.amended)
    assert amendment.value == Decimal("118000000") and amendment.unit == "USD"
    assert amendment.filed_at.isoformat() == "2024-06-04"
    assert all(
        chunk.text_hash and chunk.source_url.startswith(chunk.filing.source_url)
        for chunk in data.chunks
    )
    html = '<div style="display:none">hidden private transcript</div><h2 id="risk">Item 1A. Risks</h2><p>Visible supply chain risk statement.</p>'
    chunks = list(passages(replace(amendment.filing, form="10-Q"), html))
    assert len(chunks) == 1 and chunks[0].source_url.endswith("#risk")


def test_conflicting_duplicate_rejected():
    raw = json.loads((DATA / "apple.json").read_bytes())
    units = next(iter(raw["companyfacts"]["facts"]["us-gaap"].values()))["units"]["USD"]
    units.append(dict(units[0], val=1))
    with pytest.raises(ResearchError, match="Conflicting"):
        parse_snapshot(raw)


def test_split_heading_and_hidden_markup():
    f = load_snapshot(DATA / "apple.json").filings[0]
    html = '<table><tr><td>Item 1A.</td><td>Risk Factors</td></tr></table><div style="display:none"><span style="display:none">Hidden text</span></div><p>Single sources for components may interrupt production.</p>'
    chunks = list(passages(f, html))
    assert [(c.section, c.text) for c in chunks] == [
        (
            "Item 1A. Risk Factors",
            "Single sources for components may interrupt production.",
        )
    ]
