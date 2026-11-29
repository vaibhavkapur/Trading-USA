import copy
import json
import os
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORE = Path(os.environ.get("EMS_TEST_CORE", ROOT / "build/ems_core"))
sys.path.insert(0, str(ROOT / "src"))
from replay_io import load_file, parse, simulate  # noqa: E402


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.config, _ = load_file(ROOT / "config/demo.json")
        self.market, _ = load_file(ROOT / "fixtures/session.json")
        self.buckets = self.market["buckets"]

    def events(self, strategy="twap"):
        horizon, rows = parse(self.config, self.market)
        return simulate(CORE, self.config, strategy, horizon, rows)

    def test_known_targets(self):
        for strategy, expected in (
            ("twap", [50, 100, 150, 200, 250, 300, 350, 400]),
            ("vwap", [100, 132, 152, 192, 240, 272, 320, 400]),
            ("pov", [0, 65, 83, 83, 124, 202, 235, 326]),
        ):
            progress = [e for e in self.events(strategy) if e["event"] == "progress"]
            self.assertEqual([e["next_target"] for e in progress[:-1]], expected)

    def test_no_lookahead(self):
        for strategy in ("twap", "vwap", "pov"):
            before = self.events(strategy)
            original = self.buckets[5]["volume"]
            self.buckets[5]["volume"] = 99999
            after = self.events(strategy)
            self.assertEqual(
                [e for e in before if e["slot"] < 5], [e for e in after if e["slot"] < 5]
            )
            self.buckets[5]["volume"] = original

    def test_cancel_race_reserves_balance_until_ack(self):
        self.config.update(ttl_slots=1, urgency_bps=10000)
        records = self.events()
        child = [e for e in records if e.get("child_id") == 1]
        self.assertEqual(
            [e["event"] for e in child], ["submit", "fill", "cancel_request", "fill", "cancel_ack"]
        )
        self.assertEqual([e["shares"] for e in child if "shares" in e], [400, 90, 25, 285])
        self.assertEqual(
            [e["shares"] for e in records if e["event"] == "submit" and e["slot"] == 2], [285]
        )

    def test_halt_stale_and_gap(self):
        self.buckets[1].update(halted=True, volume=0, traded_mills=0)
        self.buckets[4]["quote_age_s"] = 16
        del self.buckets[6]
        events = self.events()
        for slot, status in ((1, "halt"), (4, "stale")):
            row = [e for e in events if e["slot"] == slot]
            self.assertEqual(row[-1]["status"], status)
            self.assertEqual(row[-1]["pending"], 0)
            self.assertFalse(any(e["event"] in ("submit", "fill") for e in row))
        jumped = [e for e in events if e["slot"] == 7]
        self.assertEqual(jumped[0]["event"], "clock_gap")
        self.assertFalse(any(e["event"] == "fill" for e in jumped))
        self.assertTrue(any(e["event"] == "submit" for e in jumped))
        self.assertGreater(jumped[-1]["behind"], 0)

    def test_kill_latches_before_matching(self):
        self.buckets[2]["kill"] = True
        events = self.events()
        self.assertEqual(events[-1]["status"], "killed")
        self.assertEqual(events[-1]["filled"], 50)
        self.assertFalse(any(e["slot"] >= 2 and e["event"] in ("fill", "submit") for e in events))
        self.assertEqual(events[-1]["pending"], 0)

    def test_session_close_and_deadline_cancel(self):
        self.market["session_close_utc"] = self.buckets[3]["utc"]
        del self.buckets[4:]
        last = self.events()[-1]
        self.assertEqual(
            (last["filled"], last["pending"], last["status"]), (75, 0, "session_close")
        )
        self.config["cap_bps"] = 0
        self.config["duration_slots"] = 3
        self.config["profile_weights"] = [1] * 3
        self.assertEqual(self.events()[-1]["status"], "deadline")

    def test_generated_invariants(self):
        rng = random.Random(47)
        for n in range(60):
            side = rng.choice(["buy", "sell"])
            cap = rng.randrange(10001)
            limit = rng.choice([None, 100040])
            self.config.update(
                side=side,
                cap_bps=cap,
                ttl_slots=rng.randint(1, 5),
                shares=rng.randint(1, 500),
                limit_mills=limit,
            )
            for b in self.buckets[1:]:
                b["volume"] = rng.randint(0, 400)
                b["traded_mills"] = (b["ask_mills"] + b["bid_mills"]) // 2 if b["volume"] else 0
            records = self.events(("twap", "pov", "vwap")[n % 3])
            resting = {}
            actual = 0
            per_bucket = {}
            for e in records:
                kind = e["event"]
                if kind == "submit":
                    self.assertNotIn(e["child_id"], resting)
                    resting[e["child_id"]] = e["shares"]
                elif kind == "fill":
                    resting[e["child_id"]] -= e["shares"]
                    self.assertGreaterEqual(resting[e["child_id"]], 0)
                    actual += e["shares"]
                    i = e["slot"]
                    per_bucket[i] = per_bucket.get(i, 0) + e["shares"]
                    self.assertLessEqual(per_bucket[i], self.buckets[i]["volume"] * cap // 10000)
                    if limit is not None:
                        self.assertTrue(
                            e["price_mills"] <= limit
                            if side == "buy"
                            else e["price_mills"] >= limit
                        )
                elif kind == "cancel_ack":
                    self.assertEqual(resting.pop(e["child_id"]), e["shares"])
                elif kind == "progress":
                    self.assertEqual((e["filled"], e["pending"]), (actual, sum(resting.values())))
                    self.assertGreaterEqual(e["available"], 0)
                    self.assertEqual(actual + e["pending"] + e["available"], self.config["shares"])
            self.assertEqual(sum(resting.values()), 0)

    def test_invalid_inputs_fail_without_report(self):
        original = copy.deepcopy(self.market)
        for key, value in (("volume", True), ("bid_mills", -1), ("utc", self.buckets[0]["utc"])):
            self.market = copy.deepcopy(original)
            self.market["buckets"][1][key] = value
            with self.assertRaises(ValueError):
                self.events()
        self.market = original
        self.market["buckets"].pop()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            path.write_text(json.dumps(self.market))
            result = subprocess.run(
                [sys.executable, ROOT / "scripts/replay.py", "--market", path, "--core", CORE],
                capture_output=True,
                text=True,
            )
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("terminal", json.loads(result.stderr)["error"])

    def test_native_rejection(self):
        for wire in (
            "EMS2\n",
            "EMS1 buy twap 100 3 3 900 500 0 1 10 0 0 0 0\n0 100 110 0 0 0 0 0\n",
        ):
            run = subprocess.run([CORE], input=wire, capture_output=True, text=True)
            self.assertEqual(run.returncode, 2)
            self.assertIn("error", json.loads(run.stderr))

    def test_profile_availability_and_vintage(self):
        self.config.update(profile_asof_utc=None, profile_weights=None)
        horizon, rows = parse(self.config, self.market, require_profile=False)
        for strategy in ("twap", "pov"):
            self.assertEqual(simulate(CORE, self.config, strategy, horizon, rows)[-1]["pending"], 0)
        with self.assertRaisesRegex(ValueError, "VWAP profile"):
            parse(self.config, self.market)
        self.config.update(profile_asof_utc=self.config["start_utc"], profile_weights=[1] * 8)
        with self.assertRaisesRegex(ValueError, "predate arrival"):
            parse(self.config, self.market)
