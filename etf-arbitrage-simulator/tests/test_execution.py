import unittest
from dataclasses import replace
from decimal import Decimal as D

from test_feed import ROOT

from etf_arb.execution import enter
from etf_arb.feed import load_feed
from etf_arb.model import Settings


class ExecutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, cls.cases = load_feed(ROOT / "fixtures/session.json")
        cls.cfg = Settings.load(ROOT / "config/base.json")

    def test_friction_rejects_a_positive_midpoint_and_crossed_edge(self):
        a = enter(self.cases[0], self.cfg)
        self.assertGreater(a.signal.gross_mid_gap, 0)
        self.assertGreater(a.signal.crossed_edge, 0)
        self.assertLess(a.signal.expected_net, 0)
        self.assertEqual(a.fills, ())
        self.assertEqual(a.status, "cost_exceeds_edge")

    def test_signed_execution_and_delayed_recheck(self):
        for index, sign in ((1, -1), (2, 1)):
            a = enter(self.cases[index], self.cfg)
            self.assertEqual(a.fills[0].filled, sign * 100)
            self.assertEqual(a.fills[1].filled, -sign * 100)
            self.assertTrue(all(leg.at == a.arrival for leg in a.fills))
            self.assertGreater(a.arrival_signal.expected_net, 0)
        case = self.cases[4]
        self.assertEqual(enter(case, self.cfg).status, "edge_lost")
        self.assertEqual(enter(case, replace(self.cfg, latency_ms=199)).status, "filled")

    def test_borrow_depth_and_fee_gates(self):
        case = self.cases[1]
        self.assertEqual(enter(case, replace(self.cfg, borrowable=())).status, "borrow_unavailable")
        self.assertEqual(
            enter(case, replace(self.cfg, fee_per_share_usd=D(2))).status, "cost_exceeds_edge"
        )
        self.assertEqual(
            enter(case, replace(self.cfg, latency_ms=60000)).status, "arrival_after_window"
        )
        frame = case.frames[0]
        quotes = dict(frame.quotes)
        quotes["ALP"] = replace(quotes["ALP"], ask_size=0)
        case = replace(case, frames=(replace(frame, quotes=quotes), *case.frames[1:]))
        self.assertEqual(enter(case, self.cfg).status, "insufficient_depth")

    def test_partial_fill_at_arrival(self):
        a = enter(self.cases[3], self.cfg)
        self.assertEqual(a.status, "partial")
        self.assertEqual([leg.filled for leg in a.fills], [-100, 100, 15])
