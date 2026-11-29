import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree

from test_feed import ROOT


def run(*args):
    return subprocess.run(
        [sys.executable, str(ROOT / "run.py"), *map(str, args)],
        capture_output=True,
        text=True,
        check=False,
    )


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if tag == "a":
            self.links.append(attrs["href"])


class WorkflowTests(unittest.TestCase):
    def test_reproducible_cli_and_expected_outputs(self):
        result = run("replay")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, run("replay").stdout)
        actual = []
        for r in json.loads(result.stdout)["events"]:
            sales = {
                c["window"]: c
                for c in r["comparisons"]
                if c["metric"] == "revenue" and c["basis"] == "GAAP"
            }
            actual.append(
                {
                    "release": r["event"]["id"],
                    "period": r["event"]["period"],
                    "revenue": sales["QoQ"]["current"],
                    "qoq_revenue_change": sales["QoQ"]["delta"],
                    "yoy_revenue_change": sales["YoY"]["delta"],
                    **{
                        k: r["bridge"][k]
                        for k in ("opening_income", "cost_contribution", "closing_income")
                    },
                    "outlook": r["guidance"][0]["direction"],
                    "consensus": r["consensus"]["status"],
                    "narrative_conflict": any(
                        a["code"] == "narrative_conflict" for a in r["alerts"]
                    ),
                }
            )
        self.assertEqual(
            actual, json.loads((ROOT / "fixtures/replay/expected.json").read_text())
        )

    def test_dashboard_links_resolve_to_source_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.html"
            result = run("demo", "--output", path, "--include-amendments")
            self.assertEqual(result.returncode, 0, result.stderr)
            tree = Links()
            tree.feed(path.read_text())
            self.assertEqual(len(tree.ids), len(set(tree.ids)))
            self.assertIn("release-2", tree.ids)
            self.assertTrue(tree.links)
            for href in tree.links:
                file, anchor = href.split("#")
                if not file:
                    self.assertIn(anchor, tree.ids)
                    continue
                doc = ElementTree.parse(path.parent / unquote(file))
                self.assertIsNotNone(doc.find(f".//*[@id='{anchor}']"), href)

    def test_heldout_scores_and_incorrect_anchor(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "holdout"
            shutil.copytree(ROOT / "fixtures/holdout", root)
            result = run("benchmark", "--fixtures", root)
            self.assertEqual(result.returncode, 0, result.stderr)
            score = json.loads(result.stdout)["cited_extraction"]
            self.assertEqual(
                (score["matched"], score["expected"], score["predicted"]), (9, 9, 9)
            )
            file = root / "mere-q2.html"
            file.write_text(file.read_text().replace('id="income-op"', 'id="moved-income"'))
            result = run("benchmark", "--fixtures", root)
            self.assertEqual(result.returncode, 1)
            scores = json.loads(result.stdout)
            self.assertEqual(scores["extraction"]["matched"], 9)
            self.assertEqual(scores["cited_extraction"]["matched"], 8)

    def test_bad_future_filing_safe_rejection_and_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "replay"
            shutil.copytree(ROOT / "fixtures/replay", root)
            file = root / "aldr-25q3.html"
            original = file.read_text()
            file.write_text(original.replace("USD millions", "EUR millions"))
            path = Path(tmp) / "report.html"
            partial = run(
                "demo", "--fixtures", root, "--output", path, "--as-of", "2025-02-18T21:05:00Z"
            )
            self.assertEqual(partial.returncode, 0)
            earlier = path.read_bytes()
            error = run("demo", "--fixtures", root, "--output", path)
            self.assertEqual(error.returncode, 2)
            self.assertIn("aldr-25q3", json.loads(error.stderr)["detail"])
            self.assertEqual(path.read_bytes(), earlier)
            file.write_text(original)
            self.assertEqual(run("demo", "--fixtures", root, "--output", path).returncode, 0)
            self.assertNotEqual(path.read_bytes(), earlier)

    def test_consensus_adapter_uses_original_release_cutoff(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "licensed.json"
            estimate = dict(
                ticker="ALDR",
                period="FY2025 Q2",
                unit="USD",
                metric="revenue",
                basis="GAAP",
                provider="Test",
                value="115000000",
                as_of="2025-02-01T00:00:00Z",
            )
            data = {
                "schema_version": 1,
                "entitled": True,
                "estimates": [
                    estimate,
                    {**estimate, "as_of": "2025-02-10T00:00:00Z", "value": "119000000"},
                ],
            }
            file.write_text(json.dumps(data))
            result = run("replay", "--include-amendments", "--consensus", file)
            self.assertEqual(result.returncode, 0, result.stderr)
            reports = json.loads(result.stdout)["events"]
            self.assertEqual(
                [r["consensus"].get("actual_minus_estimate") for r in reports],
                ["5000000", "3000000", None],
            )
            file.write_text(json.dumps({**data, "entitled": False}))
            self.assertEqual(run("replay", "--consensus", file).returncode, 2)
