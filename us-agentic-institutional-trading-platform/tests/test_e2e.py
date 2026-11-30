from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from jsonschema import validate
from desk.cli import backup
from desk.contracts import CONTRACTS
from desk.demo import run
from desk.service import Desk
from desk.validation import independent_checks


class EndToEnd(unittest.TestCase):
    def test_demo_is_repeatable_and_matches_independent_engines(self):
        with TemporaryDirectory() as tmp:
            directory = Path(tmp) / "demo"
            first = run(directory)
            self.assertEqual(first, run(directory))
            desk = Desk(directory)
            self.assertEqual(independent_checks(desk)["rust_oms"], "matched")
            self.assertEqual(first["portfolio"]["cash_cents"], 9214655)
            self.assertEqual(first["portfolio"]["positions"], {"ALFA": 39, "BRAV": 79})
            self.assertEqual(first["fills"], 7)
            snap = desk.snapshot()
            validate(snap["run"][0]["manifest"], CONTRACTS["RunManifest"])
            validate(
                snap["run"][0]["manifest"]["dataset"], CONTRACTS["DatasetManifest"]
            )
            self.assertEqual(
                backup(desk, Path(tmp) / "restored"), first["reconciliation"]
            )
