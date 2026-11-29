from copy import deepcopy
from decimal import Decimal
from dataclasses import replace

import pytest

from filing_research.domain import ResearchError, utc
from filing_research.index import Index
from filing_research.corpus import DATA, load_snapshot
from filing_research.report import generate, validate, revenue_claim


@pytest.fixture
def index():
    return Index(load_snapshot(DATA / "meridian.json"), utc("2024-03-01T00:00:00Z"))


@pytest.mark.parametrize(
    "edit",
    ["amount", "unit", "period", "swapped_id", "invented", "url", "unknown", "cutoff"],
)
def test_validator_rejects_tampering(index, edit):
    report = deepcopy(generate(index))
    trend = report["sections"]["financial_trends"][0]
    if edit in {"amount", "unit", "period"}:
        old, new = {
            "amount": ("20.00", "25.00"),
            "unit": ("USD", "EUR"),
            "period": ("2023-12-31", "2024-12-31"),
        }[edit]
        trend["text"] = trend["text"].replace(old, new)
    elif edit == "swapped_id":
        trend["evidence_ids"].reverse()
    elif edit == "invented":
        report["sections"]["risks"][0]["text"] = "Revenue will double."
    elif edit == "unknown":
        report["unknowns"].append("Buy immediately.")
    elif edit == "cutoff":
        report["as_of"] = "2025-01-01"
    else:
        report["evidence"][trend["evidence_ids"][0]]["source_url"] = (
            "https://example.org"
        )
    with pytest.raises(ResearchError):
        validate(report, index, "USD")


def test_selector_cannot_inject_claim(index):
    with pytest.raises(ResearchError, match="unsupported evidence"):
        generate(index, selector=lambda *_: "Revenue was 999 dollars")
    report = generate(index, selector=lambda *_: None)
    assert not report["sections"]["business"] and report["unknowns"]
    assert "fabricated" not in str(generate(index))


def test_zero_revenue_base(index):
    p, c = index.revenue_pair()
    assert "omitted" in revenue_claim((replace(p, value=Decimal(0)), c)).text


@pytest.mark.parametrize(
    "response,valid",
    [
        ("candidate", True),
        ("null", True),
        ("unknown", False),
        ("extra", False),
        ("invalid-json", False),
    ],
)
def test_ollama_protocol(monkeypatch, index, response, valid):
    import httpx
    import json
    from filing_research.report import local_selector

    client_class = httpx.Client

    def handle(request):
        assert str(request.url) == "http://127.0.0.1:11434/api/chat"
        body = json.loads(request.content)
        assert body["stream"] is False and "tools" not in body
        ids = body["format"]["properties"]["evidence_id"]["enum"]
        content = {
            "candidate": {"evidence_id": ids[1]},
            "null": {"evidence_id": None},
            "unknown": {"evidence_id": "x"},
            "extra": {"evidence_id": ids[1], "text": "99 dollars"},
        }.get(response)
        return httpx.Response(
            200,
            json={
                "message": {"content": json.dumps(content) if content else "not JSON"}
            },
        )

    monkeypatch.setattr(
        httpx,
        "Client",
        lambda **kwargs: client_class(transport=httpx.MockTransport(handle), **kwargs),
    )
    select = local_selector("local-test")
    if valid:
        assert bool(generate(index, selector=select)["sections"]["business"]) == (
            response == "candidate"
        )
    else:
        with pytest.raises(ResearchError, match="Local model"):
            generate(index, selector=select)
