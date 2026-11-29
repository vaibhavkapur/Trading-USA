import httpx
import pytest

from filing_research.domain import ResearchError
from filing_research.edgar import Edgar, TICKERS, resolve


def test_rate_retry_cache(tmp_path):
    now = [0.0]
    calls = []

    def sleep(seconds):
        now[0] += seconds

    def handle(request):
        assert "research@example.org" in request.headers["user-agent"]
        calls.append(now[0])
        return (
            httpx.Response(429, headers={"Retry-After": "2"})
            if len(calls) == 1
            else httpx.Response(200, content=b"{}")
        )

    with Edgar(
        tmp_path / "cache",
        "Demo research@example.org",
        transport=httpx.MockTransport(handle),
        clock=lambda: now[0],
        sleep=sleep,
    ) as client:
        assert client.get(TICKERS) == client.get(TICKERS) == b"{}"
        client.get("https://data.sec.gov/submissions/CIK0000320193.json")
        assert calls == [0.0, 2.0, 2.25]
        with pytest.raises(ResearchError, match="origin"):
            client.get("https://example.com")


def test_resolve():
    rows = {"0": {"ticker": "X", "cik_str": 123, "title": "Example"}}
    assert resolve("x", rows) == resolve("0000000123", rows)
    with pytest.raises(ResearchError, match="Unknown"):
        resolve("Y", rows)
