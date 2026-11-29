import unittest

from test_feed import ROOT

from earnings.domain import utc
from earnings.feed import read_feed
from earnings.replay import replay


class PointInTimeTests(unittest.TestCase):
    def setUp(self):
        self.feed = read_feed(ROOT / "fixtures/replay")

    def test_no_restatement_lookahead(self):
        early = replay(self.feed, utc("2025-02-04T21:05:00Z"))["events"]
        full = replay(self.feed, include_amendments=True)["events"]
        self.assertEqual(early, [full[0]])
        self.assertEqual(
            [e["bridge"]["closing_income"] for e in full], ["16000000", "15000000", "19000000"]
        )
        self.assertEqual(full[2]["bridge"]["opening_income"], "15000000")
        self.assertIn("restatement", {a["code"] for a in full[2]["alerts"]})

    def test_cited_conflict_and_guidance(self):
        latest = replay(self.feed)["events"][-1]
        conflict = next(a for a in latest["alerts"] if a["code"] == "narrative_conflict")
        self.assertEqual({c["anchor"] for c in conflict["sources"]}, {"commentary", "q-sales"})
        self.assertEqual(latest["guidance"][0]["midpoint_change"], "10000000")
        self.assertTrue(all(n["sources"] for n in latest["summary"]))
        self.assertEqual(latest["consensus"]["status"], "unavailable")

    def test_cutoff_before_first_release(self):
        self.assertEqual(replay(self.feed, utc("2024-01-01T00:00:00Z"))["events"], [])
