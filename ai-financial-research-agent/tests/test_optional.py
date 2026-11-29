"""Operator-triggered smoke tests. The default test suite has no network dependencies."""

import os

import pytest

from filing_research.domain import utc
from filing_research.edgar import Edgar
from filing_research.report import generate, local_selector
from filing_research.service import build_index
from filing_research.sync import snapshot


@pytest.mark.skipif(
    not (os.getenv("RUN_SEC_SMOKE") == "1" and os.getenv("SEC_USER_AGENT")),
    reason="live SEC smoke requires RUN_SEC_SMOKE=1 and a contact user-agent",
)
def test_live_sec(tmp_path):
    from datetime import datetime, timezone

    with Edgar(tmp_path / "cache", os.environ["SEC_USER_AGENT"]) as client:
        result = snapshot(client, "AAPL", datetime.now(timezone.utc), 1)
    assert result["company"]["cik"] == "0000320193" and len(result["filings"]) == 1


@pytest.mark.skipif(
    not os.getenv("RESEARCH_TEST_MODEL"),
    reason="set RESEARCH_TEST_MODEL to an installed local Ollama model",
)
def test_live_local_model():
    index = build_index("MRDN", utc("2024-03-15T23:59:59Z").isoformat())
    report = generate(index, selector=local_selector(os.environ["RESEARCH_TEST_MODEL"]))
    assert report["sections"]["financial_trends"]
