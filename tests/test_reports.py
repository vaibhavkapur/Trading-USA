import json
import os
import subprocess
import sys
import unittest
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from tca import Benchmark, summarize  # noqa: E402


class Reports(unittest.TestCase):
    def test_demo_matches_checked_in_report_and_repeats(self):
        cmd = [
            sys.executable,
            ROOT / "scripts/replay.py",
            "--json",
            "--core",
            os.environ.get("EMS_TEST_CORE", ROOT / "build/ems_core"),
        ]
        first = subprocess.check_output(cmd)
        self.assertEqual(first, subprocess.check_output(cmd))
        self.assertEqual(
            json.loads(first), json.loads((ROOT / "fixtures/expected_report.json").read_text())
        )

    def test_signed_shortfall_and_fractional_mid(self):
        events = [
            {"event": "fill", "shares": 20, "price_mills": 100010, "fee_mills": 20},
            {"event": "progress", "status": "deadline", "behind": 10},
        ]
        benchmark = Benchmark(Fraction(200001, 2), Fraction(100005), Fraction(100020), 0)
        config = {"shares": 30, "impact_mills": 2, "side": "sell"}
        report = summarize(config, events, benchmark)
        self.assertEqual(report["arrival_usd"], "100.0005")
        self.assertEqual(report["executed_shortfall_usd"], "-0.1700")
        self.assertEqual(report["opportunity_cost_usd"], "-0.1950")
        self.assertEqual(report["implementation_shortfall_usd"], "-0.3650")
        self.assertEqual(report["vwap_slippage_bps"], "-0.5000")
        config["side"] = "buy"
        self.assertEqual(
            summarize(config, events, benchmark)["implementation_shortfall_usd"], "0.4050"
        )

    def test_unavailable_benchmarks(self):
        row = {
            "bid_mills": 999,
            "ask_mills": 1001,
            "halted": False,
            "quote_age_s": 0,
            "volume": 0,
            "traded_mills": 0,
        }
        bench = Benchmark.from_market({0: row, 1: dict(row, quote_age_s=50)}, 10)
        self.assertIsNone(bench.vwap)
        self.assertIsNone(bench.close)
        events = [{"event": "progress", "status": "deadline", "behind": 10}]
        summary = summarize({"shares": 10, "side": "buy", "impact_mills": 0}, events, bench)
        for key in (
            "avg_fill_usd",
            "arrival_slippage_bps",
            "vwap_slippage_bps",
            "implementation_shortfall_usd",
        ):
            self.assertIsNone(summary[key])
        gap = Benchmark.from_market({0: row, 2: dict(row, volume=5, traded_mills=1000)}, 10)
        self.assertEqual(gap.missing_buckets, 1)
        self.assertIsNone(gap.vwap)
