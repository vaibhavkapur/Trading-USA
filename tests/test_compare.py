import unittest
from dataclasses import replace
from decimal import Decimal

from test_feed import ROOT

from earnings.compare import compare, fact_for, operating_bridge
from earnings.consensus import Estimate, consensus
from earnings.extract import extract
from earnings.feed import read_feed


class ArithmeticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.feed = read_feed(ROOT / "fixtures/replay")
        cls.q = cls.feed.events[-1].period
        cls.history = {e.period: extract(cls.feed, e) for e in cls.feed.events}

    def test_split_adjusted_eps_both_bases(self):
        for basis, prev, diff in [("GAAP", "1.05", ".21"), ("non-GAAP", "1.20", ".20")]:
            c = compare(self.history, self.q, "diluted_eps", basis, "QoQ")
            self.assertEqual(c.previous, Decimal(prev))
            self.assertEqual(c.delta, Decimal(diff))

    def test_ytd_derivation_and_bridge_identity(self):
        income = compare(self.history, self.q, "operating_income", "GAAP", "QoQ")
        revenue = compare(self.history, self.q, "revenue", "GAAP", "QoQ")
        self.assertEqual(income.current, 19000000)
        self.assertEqual(len(income.sources), 3)
        b = operating_bridge(revenue, income)
        self.assertEqual(
            b["opening_income"] + b["revenue_change"] + b["cost_contribution"],
            b["closing_income"],
        )
        self.assertEqual(b["cost_contribution"], -10000000)

    def test_ytd_eps_is_never_subtracted(self):
        report = self.history[self.q]
        history = {
            **self.history,
            self.q: replace(
                report, facts=tuple(f for f in report.facts if f.duration == "ytd")
            ),
        }
        self.assertIsNone(fact_for(history, self.q, "diluted_eps", "GAAP"))
        self.assertIsNone(fact_for({self.q: history[self.q]}, self.q, "revenue", "GAAP"))

    def test_nonpositive_baselines(self):
        q = self.q.back(1)
        prior = self.history[q.back(1)]
        for base in [-40, -1, 0, 1, 5, 30]:
            facts = tuple(
                replace(f, value=Decimal(base)) if f.metric == "operating_income" else f
                for f in prior.facts
            )
            c = compare(
                {**self.history, q.back(1): replace(prior, facts=facts)},
                q,
                "operating_income",
                "GAAP",
                "QoQ",
            )
            self.assertEqual(c.delta, 15000000 - base)
            self.assertEqual(c.percent is None, base <= 0)

    def test_consensus_cutoff_is_strict(self):
        e = self.feed.events[-1]
        estimate = Estimate(
            "ALDR", str(e.period), e.filed_at, Decimal(129000000), "Synthetic test"
        )
        self.assertEqual(consensus([estimate], "ALDR", e, None)["status"], "unavailable")
        from datetime import timedelta

        estimate = replace(estimate, as_of=e.filed_at - timedelta(seconds=1))
        result = consensus(
            [estimate], "ALDR", e, fact_for(self.history, e.period, "revenue", "GAAP")
        )
        self.assertEqual(result["actual_minus_estimate"], 3000000)

    def test_margin_survives_missing_prior_quarter(self):
        history = {self.q: self.history[self.q]}
        revenue = compare(history, self.q, "revenue", "GAAP", "QoQ")
        income = replace(revenue, metric="operating_income", current=Decimal("19000000"))
        bridge = operating_bridge(revenue, income)
        self.assertEqual(bridge["status"], "unavailable")
        self.assertEqual(bridge["margin_percent"], Decimal("19000000") * 100 / 132000000)
        self.assertIsNone(bridge["margin_change_pp"])
