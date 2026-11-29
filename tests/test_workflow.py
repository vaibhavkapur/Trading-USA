import json
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from filing_research.api import app
from filing_research.cli import main
from filing_research.corpus import DATA
from filing_research.edgar import Edgar, TICKERS
from filing_research.sync import snapshot
from filing_research.domain import utc

ROOT = Path(__file__).resolve().parents[1]


def test_replay_golden_and_validate(tmp_path):
    for company in ("MRDN", "AAPL"):
        out = tmp_path / "brief.json"
        assert (
            main(
                ["demo", "--company", company, "--format", "json", "--output", str(out)]
            )
            == 0
        )
        expected = ROOT / "fixtures" / f"{company.lower()}-expected.json"
        assert out.read_bytes() == expected.read_bytes()
        doc = json.loads(out.read_bytes())
        assert main(["validate", company, str(out), "--as-of", doc["as_of"]]) == 0
        assert (
            main(["validate", company, str(out), "--as-of", "2020-01-01T00:00:00Z"])
            == 2
        )


def test_api(monkeypatch):
    monkeypatch.delenv("RESEARCH_SNAPSHOT", raising=False)
    client = TestClient(app)
    params = {"as_of": "2024-03-15T23:59:59Z"}
    report = client.get("/v1/reports/999001", params=params)
    assert report.status_code == 200
    assert report.json() == json.loads(
        (ROOT / "fixtures/mrdn-expected.json").read_bytes()
    )
    assert (
        client.get("/v1/reports/AAPL", params={"as_of": "yesterday"}).status_code == 422
    )
    assert client.get("/v1/reports/XYZ", params=params).status_code == 422
    assert client.get("/v1/search/MRDN", params=dict(params, q="supplier")).json()[
        "matches"
    ]
    ajax = client.get(
        "/v1/facts/MRDN",
        params=dict(
            params,
            concept="us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax",
            unit="USD",
            start="2023-01-01",
            end="2023-12-31",
        ),
    )
    assert ajax.json()["fact"]["value"] == "120000000"
    monkeypatch.setenv("RESEARCH_SNAPSHOT", str(DATA / "apple.json"))
    assert client.get("/v1/reports/MRDN", params=params).status_code == 422


def test_mock_sec_to_rendered_brief(tmp_path):
    raw = json.loads((DATA / "meridian.json").read_bytes())
    rows = raw["filings"]
    mapping = {
        "acceptanceDateTime": "accepted_at",
        "accessionNumber": "accession",
        "form": "form",
        "filingDate": "filed",
        "reportDate": "period",
        "primaryDocument": "document",
    }
    recent = {k: [r[v] for r in rows] for k, v in mapping.items()}

    def sec(request):
        url = str(request.url)
        if url == TICKERS:
            data = {"0": {"ticker": "MRDN", "title": "Meridian", "cik_str": 999001}}
        elif "/submissions/" in url:
            data = {"cik": "0000999001", "filings": {"recent": recent}}
        elif "/companyfacts/" in url:
            data = raw["companyfacts"]
        else:
            return httpx.Response(
                200,
                content=next(
                    r["html"] for r in rows if url.endswith("/" + r["document"])
                ).encode(),
            )
        return httpx.Response(200, json=data)

    with Edgar(
        tmp_path / "cache",
        "Unit test dev@example.org",
        transport=httpx.MockTransport(sec),
        sleep=lambda _: None,
    ) as client:
        result = snapshot(client, "MRDN", utc("2024-03-01T00:00:00Z"), 2)
    assert len(result["filings"]) == 1
    path = tmp_path / "snapshot.json"
    path.write_text(json.dumps(result))
    out = tmp_path / "brief.md"
    assert (
        main(
            [
                "report",
                "999001",
                "--snapshot",
                str(path),
                "--as-of",
                "2024-03-01T00:00:00Z",
                "--output",
                str(out),
            ]
        )
        == 0
    )
    assert "+20.00%" in out.read_text()
    assert "https://www.sec.gov/Archives/" in out.read_text()


def test_cik_without_ticker_or_xbrl_history(tmp_path):
    raw = json.loads((DATA / "meridian.json").read_bytes())
    row = raw["filings"][0]
    recent = {
        "acceptanceDateTime": [row["accepted_at"]],
        "accessionNumber": [row["accession"]],
        "filingDate": [row["filed"]],
        "reportDate": [row["period"]],
        "primaryDocument": [row["document"]],
        "form": [row["form"]],
    }

    def handler(request):
        if "/submissions/" in request.url.path:
            return httpx.Response(
                200,
                json={
                    "name": "Unlisted Company",
                    "cik": 999001,
                    "tickers": [],
                    "filings": {"recent": recent},
                },
            )
        if "/companyfacts/" in request.url.path:
            return httpx.Response(404)
        assert request.url.path.endswith("annual.htm")
        return httpx.Response(200, text=row["html"])

    with Edgar(
        tmp_path / "cache",
        "Test dev@example.org",
        transport=httpx.MockTransport(handler),
        sleep=lambda _: None,
    ) as client:
        result = snapshot(client, "999001", utc("2024-03-01T00:00:00Z"), 1)
    assert result["company"]["name"] == "Unlisted Company"
    assert result["companyfacts"]["facts"] == {}
