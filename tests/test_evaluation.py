import math
import unittest
from datetime import timedelta
from decimal import Decimal

from test_domain import ROOT

from prediction_market.domain import Policy, Replay
from prediction_market.evaluation import evaluate
from prediction_market.observations import market_views


class EvaluationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.replay = Replay.model_validate_json(
            (ROOT / "fixtures/replay.json").read_bytes()
        )
        cls.policy = Policy.model_validate_json(
            (ROOT / "config/policy.json").read_bytes()
        )
        cls.views = market_views(cls.replay, cls.policy)

    def test_hand_calculation(self):
        report = evaluate(self.views, self.policy)
        self.assertEqual(
            (report.scored, report.determinate, report.contracts), (4, 7, 10)
        )
        self.assertAlmostEqual(
            report.brier_score, (0.14**2 + 0.43**2 + 0.37**2 + 0.27**2) / 4
        )
        self.assertAlmostEqual(
            report.log_loss, -sum(math.log(x) for x in [0.86, 0.57, 0.63, 0.73]) / 4
        )
        self.assertEqual([b.count for b in report.bins], [1, 1, 1, 1, 0])
        self.assertEqual(report.bins[2].observed_frequency, 1)
        self.assertIsNone(report.bins[-1].mean_probability)
        self.assertEqual(
            report.exclusions,
            dict.fromkeys(
                [
                    "void",
                    "ambiguous",
                    "unresolved",
                    "thin_depth",
                    "stale_quote",
                    "empty_book",
                ],
                1,
            ),
        )

    def test_forecast_unaffected_by_outcome(self):
        changed = self.replay.resolutions[0].model_copy(update={"outcome": "yes"})
        replay = self.replay.model_copy(update={"resolutions": [changed]})
        self.assertEqual(
            market_views(replay, self.policy)[0].forecast, self.views[0].forecast
        )

    def test_empty_sample_and_pending_cutoff(self):
        replay = self.replay.model_copy(
            update={"as_of": self.views[0].forecast.cutoff - timedelta(seconds=1)}
        )
        views = market_views(replay, self.policy)
        self.assertTrue(
            all(
                v.forecast.warnings == ["cutoff_pending"] and v.resolution is None
                for v in views
            )
        )
        report = evaluate(views, self.policy)
        self.assertIsNone(report.brier_score)
        self.assertIsNone(report.log_loss)
        self.assertIsNone(report.determinate_coverage)
        self.assertEqual(report.catalog_coverage, 0)

    def test_extreme_price_bin_and_log_loss(self):
        view = self.views[0]  # settled NO
        for value, idx, loss in [
            (0, 0, 0),
            (1, -1, -math.log(self.policy.log_loss_epsilon)),
        ]:
            forecast = view.forecast.model_copy(update={"yes_mid": Decimal(value)})
            report = evaluate(
                [view.model_copy(update={"forecast": forecast})], self.policy
            )
            self.assertEqual(report.bins[idx].count, 1)
            self.assertEqual(report.log_loss, loss)
