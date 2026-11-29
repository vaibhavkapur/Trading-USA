import json
import os
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from zipfile import ZipFile

from test_domain import ROOT, inputs

from quantbt.domain import DatasetManifest, StrategyConfig, load_json
from quantbt.lean import prepare


class WorkflowTests(unittest.TestCase):
    def test_demo_from_cli_and_archived_reproduction(self):
        with tempfile.TemporaryDirectory() as tmp:

            def cli(*args):
                p = subprocess.run(
                    [sys.executable, "-m", "quantbt", "--store", tmp, *args],
                    cwd=ROOT,
                    env={**os.environ, "PYTHONPATH": "src"},
                    capture_output=True,
                    text=True,
                    check=True,
                )
                return json.loads(p.stdout)

            demo = cli("demo")
            metrics = {
                s["strategy"]: load_json(Path(tmp) / s["run_id"] / "metrics.json")[
                    "metrics"
                ]
                for s in demo["comparison"]
            }
            self.assertEqual(
                metrics,
                load_json(ROOT / "fixtures/expected-metrics.json")["strategies"],
            )
            self.assertEqual(len(cli("list")), 3)
            rid = demo["reproduced"]
            self.assertEqual(cli("inspect", rid)["spec"]["engine_version"], "fixture/1")
            self.assertEqual(cli("reproduce", rid), {"reproduced": rid})

    def test_native_export_cutoff_and_zip_contents(self):
        _, data = inputs()
        dataset = DatasetManifest.parse(data)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            prepare(
                root,
                StrategyConfig.parse(load_json(ROOT / "config/lean-smoke.json")),
                dataset,
            )
            zips = sorted((root / "usa/minute/qfix").glob("*.zip"))
            self.assertEqual(len(zips), 13)
            self.assertEqual(zips[-1].name, "20241205_trade.zip")
            with ZipFile(zips[8]) as z:
                rows = z.read(z.namelist()[0]).decode().splitlines()
            self.assertEqual(rows[-1].split(",")[:2], ["46740000", "1050000"])

    @unittest.skipUnless(
        os.getenv("QUANTBT_TEST_LEAN") == "1",
        "opt-in: set QUANTBT_TEST_LEAN=1 with pinned image installed",
    )
    def test_native_engine_against_fixture(self):
        from quantbt.engine import replay
        from quantbt.lean import run_lean

        cfg = StrategyConfig.parse(load_json(ROOT / "config/strategy.json"))
        data = DatasetManifest.parse(inputs()[1])
        for name in ("buy_hold", "moving_average", "mean_reversion"):
            with self.subTest(strategy=name):
                strategy = replace(cfg, strategy=name)
                expected = replay(strategy, data)
                native = run_lean(strategy, data)
                self.assertEqual(native.trades, expected.trades)
                self.assertEqual(native.equity, expected.equity)
