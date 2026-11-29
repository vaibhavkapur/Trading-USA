import unittest
from dataclasses import replace
from decimal import Decimal as D

from test_feed import ROOT

from etf_arb.feed import InputError, load_feed
from etf_arb.ledger import run_episode
from etf_arb.model import Settings


class LedgerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, cls.cases = load_feed(ROOT / "fixtures/session.json")
        cls.cfg = Settings.load(ROOT / "config/base.json")

    def test_both_conversion_directions_reconcile(self):
        for case in self.cases[1:3]:
            result = run_episode(case, self.cfg)
            ledger = result.settlement
            self.assertEqual(ledger.converted_units, 1)
            self.assertEqual(ledger.cash, ledger.pnl)
            self.assertEqual(ledger.pnl, ledger.attribution.total)
            self.assertEqual(ledger.pnl, result.attempt.arrival_signal.expected_net)
            self.assertTrue(all(v == 0 for v in ledger.inventory.positions.values()))
            self.assertGreater(ledger.attribution.borrow, 0)
            self.assertGreater(ledger.attribution.funding, 0)
        split = run_episode(self.cases[1], self.cfg).settlement
        self.assertEqual(split.pre_conversion_shares["ALP"], 200)

    def test_partial_residual_mark_and_no_conversion(self):
        result = run_episode(self.cases[3], self.cfg)
        ledger = result.settlement
        self.assertEqual(ledger.converted_units, 0)
        self.assertEqual(ledger.attribution.conversion_fee, 0)
        self.assertEqual(ledger.inventory.mismatch_shares, {"ALP": 0, "BET": -35})
        self.assertEqual(ledger.inventory.hedge_tracking_pnl, D("-52.5"))
        self.assertEqual(ledger.inventory.gross_tracking_exposure, D("2782.5"))
        self.assertEqual(ledger.entry_cash, -sum(f.principal + f.fee for f in result.attempt.fills))
        self.assertEqual(
            ledger.pnl,
            ledger.cash
            + sum(q * ledger.close_marks[s] for s, q in ledger.inventory.positions.items()),
        )
        self.assertLess(ledger.pnl, 0)

    def test_depth_sweep_conserves_positions_and_equity(self):
        case = self.cases[3]
        book = case.frames[1]
        for depth in range(0, 52):
            quotes = dict(book.quotes)
            quotes["BET"] = replace(quotes["BET"], ask_size=depth)
            frames = (case.frames[0], replace(book, quotes=quotes), *case.frames[2:])
            ledger = run_episode(replace(case, frames=frames), self.cfg).settlement
            self.assertEqual(ledger.pnl, ledger.attribution.total)
            self.assertEqual(ledger.inventory.mismatch_shares["BET"], min(50, depth) - 50)

    def test_unmarkable_inventory_stops_report(self):
        case = self.cases[3]
        close = replace(case.frames[-1], quotes={})
        with self.assertRaisesRegex(InputError, "cannot mark open positions"):
            run_episode(replace(case, frames=(*case.frames[:-1], close)), self.cfg)
