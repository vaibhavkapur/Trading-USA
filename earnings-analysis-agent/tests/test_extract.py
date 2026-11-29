import unittest
from decimal import Decimal

from test_feed import ROOT

from earnings.extract import extract
from earnings.feed import read_feed


class ExtractionTests(unittest.TestCase):
    def setUp(self):
        self.feed = read_feed(ROOT / "fixtures/replay")

    def test_scale_duration_basis_and_evidence(self):
        disclosure = extract(self.feed, self.feed.events[-1])
        facts = {(f.metric, f.duration, f.basis): f for f in disclosure.facts}
        sales = facts["revenue", "quarter", "GAAP"]
        self.assertEqual(sales.value, 132000000)
        self.assertEqual(sales.sources[0].quote, "Revenue | GAAP | 132")
        self.assertEqual(facts["revenue", "ytd", "GAAP"].value, 360000000)
        self.assertEqual(facts["diluted_eps", "quarter", "non-GAAP"].value, Decimal("1.40"))
        self.assertEqual(disclosure.guidance[0].low, 510000000)
        self.assertEqual(disclosure.claims[0].direction, "decreased")

    def test_negative_operating_income(self):
        disclosure = extract(self.feed, self.feed.events[2])
        self.assertEqual(
            next(f.value for f in disclosure.facts if f.metric == "operating_income"), -2000000
        )
