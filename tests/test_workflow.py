import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_feed import ROOT

from etf_arb.feed import InputError, parse_json


def invoke(output, *extra):
    return subprocess.run(
        [sys.executable, "-m", "etf_arb.cli", "--output", str(output), *extra],
        cwd=output.parent,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        text=True,
    )


class WorkflowTests(unittest.TestCase):
    def test_cli_matches_golden_and_retries_identically(self):
        expected = json.loads((ROOT / "fixtures/expected.json").read_text())
        with tempfile.TemporaryDirectory() as work:
            output = Path(work) / "runs"
            first = invoke(output)
            self.assertEqual(first.returncode, 0, first.stderr)
            run = Path(json.loads(first.stdout)["directory"])
            report = json.loads((run / "report.json").read_text())
            self.assertEqual(report["summary"], expected["summary"])
            self.assertEqual(
                [r["attempt"]["status"] for r in report["episodes"]], expected["statuses"]
            )
            self.assertEqual(
                [r["settlement"] and r["settlement"]["pnl"] for r in report["episodes"]],
                expected["episode_pnl_usd"],
            )
            self.assertEqual(
                [r["marked_pnl_usd"] for r in report["sensitivity"]],
                expected["sensitivity_pnl_usd"],
            )
            html = (run / "dashboard.html").read_text()
            self.assertIn("Partial hedge", html)
            self.assertIn("-18.74", html)
            self.assertEqual(invoke(output).stdout, first.stdout)
            self.assertEqual(list(output.resolve().iterdir()), [run])

    def test_invalid_run_fails_without_publishing(self):
        raw = json.loads((ROOT / "fixtures/session.json").read_text())
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "broken.json"
            output = Path(work) / "runs"
            for change in ("schema", "crossed", "close"):
                broken = json.loads(json.dumps(raw))
                if change == "schema":
                    broken["schema_version"] = 2
                elif change == "crossed":
                    broken["episodes"][0]["frames"][0]["quotes"]["SYN"]["ask"] = "1"
                else:
                    broken["episodes"][1]["frames"][-1]["quotes"] = {}
                path.write_text(json.dumps(broken))
                failed = invoke(output, "--feed", str(path))
                self.assertEqual(failed.returncode, 2, failed.stderr)
                self.assertEqual(json.loads(failed.stderr)["event"], "replay_failed")
                self.assertFalse(output.exists())

    def test_duplicate_input_key_rejected(self):
        with self.assertRaisesRegex(InputError, "duplicate"):
            parse_json(b'{"schema_version":1,"schema_version":1}')

    def test_notebook_executes_all_cells(self):
        nb = json.loads((ROOT / "notebooks/replay.ipynb").read_text())
        scope = {}
        original = Path.cwd()
        original_path = sys.path.copy()
        try:
            os.chdir(ROOT / "notebooks")
            with contextlib.redirect_stdout(io.StringIO()):
                for cell in nb["cells"]:
                    if cell["cell_type"] == "code":
                        exec(compile("".join(cell["source"]), cell["id"], "exec"), scope)
        finally:
            os.chdir(original)
            sys.path[:] = original_path
