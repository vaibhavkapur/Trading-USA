import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from test_domain import inputs

from quantbt.domain import ExperimentError
from quantbt.registry import launch, reproduce, verify


class RegistryTests(unittest.TestCase):
    def test_concurrent_and_tampered_runs(self):
        cfg, data = inputs()
        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp)

            def run(i):
                return launch(store, "fixture", cfg, data)

            with ThreadPoolExecutor(max_workers=3) as pool:
                ids = list(pool.map(run, range(3)))
            self.assertEqual(len(set(ids)), 1)
            rid = ids[0]
            self.assertEqual(reproduce(store, rid), rid)
            self.assertEqual(verify(store, rid)["spec"]["seed"], 16)
            (store / rid / "trades.json").write_text("[]")
            with self.assertRaisesRegex(ExperimentError, "checksum mismatch"):
                reproduce(store, rid)
            with self.assertRaises(ExperimentError):
                run(0)

    def test_invalid_input_never_publishes(self):
        cfg, data = inputs()
        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp)
            with self.assertRaises(ValueError):
                launch(store, "fixture", {**cfg, "lookback": -1}, data)
            self.assertFalse(list(store.iterdir()))
