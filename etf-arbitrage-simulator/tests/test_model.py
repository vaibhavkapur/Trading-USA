import unittest
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal as D

from test_feed import ROOT

from etf_arb.feed import load_feed
from etf_arb.model import BookError, Settings, value


class ValuationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, cls.episodes = load_feed(ROOT / "fixtures/session.json")
        cls.cfg = Settings.load(ROOT / "config/base.json")

    def test_normalization_and_bounds(self):
        frame = self.episodes[1].frames[0]
        for scale in (1, 2, 3, 10, 1000):
            b = frame.basket
            holdings = tuple(
                replace(h, shares_per_unit=h.shares_per_unit * scale) for h in b.holdings
            )
            scaled = replace(
                b, unit_shares=b.unit_shares * scale, cash_usd=b.cash_usd * scale, holdings=holdings
            )
            v = value(replace(frame, basket=scaled), frame.at, self.cfg)
            self.assertEqual((v.bid, v.mid, v.ask), (D("99.97"), D(100), D("100.03")))

    def test_split_preserves_value_and_rejects_old_quotes(self):
        case = self.episodes[1]
        self.assertEqual(value(case.frames[-1], case.close, self.cfg).mid, D(100))
        last = case.frames[-1]
        quotes = dict(last.quotes)
        quotes["ALP"] = replace(quotes["ALP"], timestamp=last.at - timedelta(milliseconds=1))
        with self.assertRaisesRegex(BookError, "pre_split_quote"):
            value(replace(last, quotes=quotes), last.at, self.cfg)

    def test_invalid_books(self):
        for case, reason in zip(self.episodes[-2:], ("stale_quote", "timestamp_skew")):
            with self.assertRaisesRegex(BookError, reason):
                value(case.frames[0], case.decision, self.cfg)
        frame = self.episodes[0].frames[0]
        with self.assertRaisesRegex(BookError, "missing_quote"):
            value(replace(frame, quotes={}), frame.at, self.cfg)
        quotes = dict(frame.quotes)
        quotes["SYN"] = replace(quotes["SYN"], timestamp=frame.at + timedelta(milliseconds=1))
        with self.assertRaisesRegex(BookError, "future_quote"):
            value(replace(frame, quotes=quotes), frame.at + timedelta(seconds=1), self.cfg)
