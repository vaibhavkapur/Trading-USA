import unittest
from pathlib import Path

from etf_arb.feed import load_feed

ROOT = Path(__file__).resolve().parents[1]


class FeedTests(unittest.TestCase):
    def test_split_activates_only_on_effective_frame(self):
        _, episodes = load_feed(ROOT / "fixtures/session.json")
        case = episodes[1]
        self.assertEqual(case.snapshot(case.decision).basket.holdings[0].shares_per_unit, 100)
        self.assertEqual(case.snapshot(case.close).basket.holdings[0].shares_per_unit, 200)
        self.assertEqual(case.frames[0].basket.version, 1)
