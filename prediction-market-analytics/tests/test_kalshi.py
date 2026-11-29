import os
import unittest
from datetime import UTC, datetime

import httpx

from prediction_market.kalshi import URL, CatalogError, catalog

NOW = datetime(2026, 1, 15, tzinfo=UTC)
ROW = {
    "ticker": "X",
    "event_ticker": "E",
    "status": "active",
    "market_type": "binary",
    "close_time": "2026-01-16T00:00:00Z",
    "updated_time": "2026-01-01T00:00:00Z",
}


class AdapterTests(unittest.TestCase):
    def run_catalog(self, responses, **kw):
        self.calls = []
        self.delays = []

        def request(req):
            self.calls.append(req)
            self.assertEqual(req.method, "GET")
            self.assertEqual(str(req.url).split("?")[0], URL)
            self.assertNotIn("authorization", req.headers)
            return responses.pop(0)

        with httpx.Client(transport=httpx.MockTransport(request)) as client:
            return catalog(
                client, "SERIES", clock=lambda: NOW, sleep=self.delays.append, **kw
            )

    def test_page_rate_limit_and_staleness(self):
        result = self.run_catalog(
            [
                httpx.Response(429, headers={"Retry-After": "3"}),
                httpx.Response(200, json={"markets": [ROW], "cursor": "next"}),
                httpx.Response(
                    200,
                    json={
                        "markets": [dict(ROW, ticker="Y", status="closed")],
                        "cursor": "",
                    },
                ),
            ]
        )
        self.assertEqual(self.delays, [3])
        self.assertEqual([r.state for r in result.markets], ["stale", "closed"])
        self.assertEqual(self.calls[-1].url.params["cursor"], "next")

    def test_budget_and_resume(self):
        result = self.run_catalog(
            [httpx.Response(200, json={"markets": [], "cursor": "next"})], max_pages=1
        )
        self.assertEqual(result.next_cursor, "next")
        self.run_catalog(
            [httpx.Response(200, json={"markets": [], "cursor": ""})],
            cursor=result.next_cursor,
        )
        self.assertEqual(self.calls[0].url.params["cursor"], "next")

    def test_rejections(self):
        for pages in (
            [httpx.Response(429)] * 3,
            [httpx.Response(403)],
            [httpx.Response(302, headers={"Location": "https://example.com/"})],
            [httpx.Response(200, json={})],
            [httpx.Response(200, json={"markets": [], "cursor": "loop"})] * 2,
        ):
            with self.assertRaises(CatalogError):
                self.run_catalog(pages)

    @unittest.skipUnless(
        os.getenv("KALSHI_DEMO_SMOKE") == "1", "external demo access is opt-in"
    )
    def test_external_demo(self):
        with httpx.Client(timeout=10, trust_env=False) as client:
            self.assertEqual(catalog(client, "KXHIGHNY", max_pages=1).pages, 1)
