import unittest
from pathlib import Path

from microstructure.domain import DataError, Quote, Trade, read_dataset


class Contracts(unittest.TestCase):
    def test_fixture(self):
        manifest, events = read_dataset(Path(__file__).resolve().parents[1] / "fixtures")
        self.assertEqual(len(events), 198)
        self.assertEqual(len({e.session for e in events}), 2)
        self.assertEqual(manifest.seed, 41)

    def test_units_and_status(self):
        self.assertEqual(Quote(10, 10, 1, 2).status, "locked")
        self.assertEqual(Quote(11, 10, 1, 2).status, "crossed")
        self.assertEqual(Quote(11, 12, 1, 0).status, "zero_depth")
        for price in (True, 0, 1.5):
            with self.assertRaises(DataError):
                Trade(price, 1, "buy")
