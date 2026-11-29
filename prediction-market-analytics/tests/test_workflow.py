import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
from test_domain import ROOT

from prediction_market.app import create_app, dashboard
from prediction_market.cli import main
from prediction_market.report import consistency, load_report


class WorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = load_report()
        cls.expected = json.loads((ROOT / "fixtures/expected.json").read_text())

    def test_offline_golden(self):
        report = self.report
        e = report.evaluation
        for key in (
            "contracts",
            "determinate",
            "scored",
            "exclusions",
            "catalog_coverage",
        ):
            self.assertEqual(getattr(e, key), self.expected[key])
        for key in ("brier_score", "log_loss"):
            self.assertAlmostEqual(getattr(e, key), self.expected[key], places=14)
        self.assertEqual([b.count for b in e.bins], self.expected["bin_counts"])
        (check,) = report.consistency
        self.assertEqual(
            [str(check.bid_sum_usd), str(check.ask_sum_usd)],
            self.expected["north_bounds_usd"],
        )
        self.assertEqual(check.status, "outside_bounds")
        self.assertEqual(load_report().model_dump_json(), report.model_dump_json())

    def test_incomplete_and_contradictory_groups(self):
        markets = list(self.report.markets)
        m = markets[1]
        markets[1] = m.model_copy(
            update={
                "forecast": m.forecast.model_copy(update={"warnings": ["thin_depth"]})
            }
        )
        self.assertEqual(
            consistency(self.report.events, markets)[0].status, "insufficient_data"
        )
        m = markets[0]
        markets[0] = m.model_copy(
            update={"resolution": m.resolution.model_copy(update={"outcome": "yes"})}
        )
        with self.assertRaisesRegex(ValueError, "contradictory settlements"):
            consistency(self.report.events, markets)

    def test_empty_quotes_and_unsupported_version(self):
        replay = json.loads((ROOT / "fixtures/replay.json").read_bytes())
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "input.json"
            replay["quotes"] = []
            path.write_text(json.dumps(replay))
            report = load_report(path)
            self.assertEqual(report.evaluation.scored, 0)
            self.assertTrue(
                all(v.forecast.warnings == ["missing_quote"] for v in report.markets)
            )
            replay["schema_version"] = 2
            path.write_text(json.dumps(replay))
            with self.assertRaises(ValueError):
                load_report(path)

    def test_html_data_block_escapes_untrusted_titles(self):
        p = self.report.provenance.model_copy(
            update={"dataset": "</script><script>alert(123456)</script>"}
        )
        html = dashboard(self.report.model_copy(update={"provenance": p}))
        self.assertNotIn(p.dataset, html)

    def test_demo_command_and_atomic_rejection(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "dashboard.html"
            args = ["market-lab", "demo", "--output", str(out)]
            with patch("sys.argv", args), redirect_stdout(io.StringIO()) as stdout:
                self.assertEqual(main(), 0)
                self.assertEqual(json.loads(stdout.getvalue())["scored"], 4)
            before = out.read_bytes()
            payload = before.split(b'<script id="report" type="application/json">', 1)[
                1
            ].split(b"</script>", 1)[0]
            self.assertEqual(json.loads(payload), self.report.model_dump(mode="json"))
            with (
                patch("sys.argv", [*args, "--fixture", str(out)]),
                redirect_stderr(io.StringIO()) as stderr,
            ):
                self.assertEqual(main(), 1)
                self.assertEqual(
                    json.loads(stderr.getvalue())["event"], "command_failed"
                )
            self.assertEqual(out.read_bytes(), before)


class ApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_public_routes(self):
        report = load_report()
        transport = httpx.ASGITransport(app=create_app(report))
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test"
        ) as client:
            self.assertEqual(
                (await client.get("/api/v1/report")).json(),
                report.model_dump(mode="json"),
            )
            market = (await client.get("/api/v1/markets/N-MILD")).json()
            self.assertEqual(market["resolution"]["outcome"], "yes")
            self.assertEqual(
                (await client.get("/api/v1/markets/unknown")).status_code, 404
            )
            self.assertEqual((await client.post("/api/v1/report")).status_code, 405)
            self.assertIn("Probability history", (await client.get("/")).text)
