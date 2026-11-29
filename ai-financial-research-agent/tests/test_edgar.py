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


@pytest.mark.parametrize(
    "status,header,count",
    [
        (403, {}, 1),
        (302, {"Location": "https://example.org"}, 1),
        (503, {}, 3),
        (429, {"Retry-After": "120"}, 1),
    ],
)
def test_terminal_errors(tmp_path, status, header, count):
    calls = []

    def handle(request):
        calls.append(request)
        return httpx.Response(status, headers=header)

    with Edgar(
        tmp_path / "cache",
        "Test dev@example.org",
        transport=httpx.MockTransport(handle),
        sleep=lambda _: None,
    ) as client:
        with pytest.raises(ResearchError):
            client.get(TICKERS)
    assert len(calls) == count


def test_invalid_contact_and_corrupt_cache(tmp_path):
    with pytest.raises(ResearchError, match="contact"):
        Edgar(tmp_path / "cache", "")
    with Edgar(
        tmp_path / "cache",
        "Test dev@example.org",
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json={})),
    ) as client:
        client.get(TICKERS)
        with client.db:
            client.db.execute("UPDATE responses_v1 SET body=x'ff'")
        with pytest.raises(ResearchError, match="digest"):
            client.get(TICKERS)
