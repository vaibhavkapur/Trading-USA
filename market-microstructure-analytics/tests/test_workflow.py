import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

import duckdb

from microstructure.databento import fetch
from microstructure.domain import DataError, read_dataset
from microstructure.pipeline import run

ROOT = Path(__file__).resolve().parents[1]


class DashboardMarkup(HTMLParser):
    def __init__(self):
        super().__init__()
        self.options = []
        self.sections = {}
        self.sessions = 0

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "section":
            self.sections[attributes["data-id"]] = (
                attributes["data-symbol"],
                attributes["data-scope"],
            )
        elif tag == "option":
            self.options.append(attributes["value"])
        elif tag == "article":
            self.sessions += 1


class Workflow(unittest.TestCase):
    def test_offline_workflow(self):
        expected = json.loads((ROOT / "fixtures/expected.json").read_text())
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            process = subprocess.run(
                [sys.executable, "-m", "microstructure.cli", "replay", "--out", str(out)],
                cwd=ROOT,
                text=True,
                capture_output=True,
                check=True,
            )
            self.assertEqual(json.loads(process.stdout)["events"], 198)
            summary = json.loads((out / "summary.json").read_text())
            self.assertEqual(summary["counts"], expected["counts"])
            self.assertEqual(
                [
                    [r[k] for k in ("session", "horizon_ms", "trades", "covered")]
                    for r in summary["coverage"]
                    if (r["instrument"], r["scope"]) == ("ALFA", "COMPOSITE")
                ],
                expected["alfa_composite"],
            )
            with duckdb.connect() as conn:
                medians = conn.execute(
                    "select session,scope,median(spread_usd),median(depth_shares) from read_parquet(?) where instrument='ALFA' group by all order by 1,2",
                    [str(out / "features.parquet")],
                ).fetchall()
                self.assertEqual([list(r) for r in medians], expected["alfa_medians"])
                for name, count in expected["counts"].items():
                    table = "quality" if name == "quality_issues" else name
                    result = conn.execute(
                        "select count(*), min(schema_version) from read_parquet(?)",
                        [str(out / f"{table}.parquet")],
                    ).fetchone()
                    self.assertEqual(result, (count, 1))
            lineage = json.loads((out / "lineage.json").read_text())
            for name, digest in lineage["artifacts"].items():
                self.assertEqual(hashlib.sha256((out / name).read_bytes()).hexdigest(), digest)
            markup = DashboardMarkup()
            markup.feed((out / "dashboard.html").read_text())
            self.assertEqual(markup.options, list(markup.sections))
            self.assertEqual(
                set(markup.sections.values()),
                {
                    (symbol, scope)
                    for symbol in ("ALFA", "BRVO")
                    for scope in ("COMPOSITE", "XNAS", "XNYS")
                },
            )
            self.assertEqual(markup.sessions, 12)
            second = Path(tmp) / "second"
            run(ROOT / "fixtures", ROOT / "config/replay.json", second)
            self.assertEqual(
                (out / "summary.json").read_bytes(), (second / "summary.json").read_bytes()
            )
            with self.assertRaisesRegex(DataError, "destination exists"):
                run(ROOT / "fixtures", ROOT / "config/replay.json", out)

    def test_failed_run_is_private_and_retryable(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            with (
                patch("microstructure.pipeline.dashboard", side_effect=OSError("disk full")),
                self.assertRaises(OSError),
            ):
                run(ROOT / "fixtures", ROOT / "config/replay.json", out)
            self.assertFalse(out.exists())
            self.assertEqual(list(Path(tmp).iterdir()), [])
            run(ROOT / "fixtures", ROOT / "config/replay.json", out)

    def test_corrupt_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source"
            shutil.copytree(ROOT / "fixtures", source)
            with (source / "events.jsonl").open("ab") as f:
                f.write(b"oops")
            with self.assertRaisesRegex(DataError, "checksum mismatch"):
                read_dataset(source)

    @unittest.skipUnless(
        os.getenv("RUN_DATABENTO_SMOKE") == "1" and os.getenv("DATABENTO_API_KEY"),
        "private historical smoke requires opt-in and DATABENTO_API_KEY",
    )
    def test_historical_smoke(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "private"
            fetch(
                "AAPL",
                "2025-05-12T13:30:00Z",
                "2025-05-12T13:30:01Z",
                os.environ.get("DATABENTO_BUDGET_USD", "0"),
                dest,
            )
            run(dest, ROOT / "config/replay.json", Path(tmp) / "analysis")
