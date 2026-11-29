import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state = Path(self.tmp.name)

    def cli(self, *args, succeeds=True):
        result = subprocess.run(
            [sys.executable, str(ROOT / "desk.py"), "--state", str(self.state), *args],
            cwd=self.state,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0 if succeeds else 1, result.stderr)
        return json.loads(result.stdout if succeeds else result.stderr)

    def test_complete_offline_workflow(self):
        expected = json.loads((ROOT / "fixtures" / "expected_demo.json").read_text())
        demo = self.cli("demo")
        self.assertEqual(self.cli("demo"), demo)
        dashboard = Path(demo["dashboard"]).read_text()
        for case in demo["experiments"]:
            key = case["ticket"]
            bundle = json.loads(Path(case["audit"]).read_text())
            state = {event["stage"]: event["payload"] for event in bundle["events"]}
            metrics = state["reviews"]["risk"]["measurements"]
            actual = {"status": case["status"], "net_pnl_cents": case["net_pnl_cents"]}
            actual.update({k: metrics[k] for k in expected[key] if k not in actual})
            self.assertEqual(actual, expected[key])
            self.assertEqual(self.cli("verify", case["audit"])["verified_head"], bundle["head"])
            self.assertIn(f"href='#{key}'", dashboard)
        self.cli(
            "review",
            "baseline",
            "accepted",
            "--reviewer",
            "Test human",
            "--rationale",
            "Reviewed both checks",
        )
        export = self.cli("export", "baseline")
        self.assertEqual(self.cli("verify", export["audit"])["status"], "accepted")
        self.assertTrue(Path(demo["experiments"][0]["audit"]).exists())

    def test_failure_and_display_injection(self):
        message = self.cli(
            "run",
            "early",
            "--brief",
            "<script>alert(1)</script>",
            "--as-of",
            "2024-10-01T00:00:00Z",
            succeeds=False,
        )
        self.assertIn("no filing", message["message"])
        self.cli("review", "early", "accepted", "--reviewer", "x", "--rationale", "x", succeeds=False)
        page = Path(self.cli("dashboard")["dashboard"]).read_text()
        self.assertIn("&lt;script&gt;", page)
        self.assertNotIn("<script>", page)
        self.assertIn("Stage failed", page)
        export = self.cli("export", "early")
        self.assertEqual(self.cli("verify", export["audit"])["events"], 2)

    def test_changed_bundle_is_detected(self):
        audit = self.cli("demo")["experiments"][0]["audit"]
        bundle = json.loads(Path(audit).read_text())
        bundle["events"][0]["payload"]["brief"] = "altered"
        target = self.state / "tampered.json"
        target.write_text(json.dumps(bundle))
        self.assertIn("broken event chain", self.cli("verify", str(target), succeeds=False)["message"])
