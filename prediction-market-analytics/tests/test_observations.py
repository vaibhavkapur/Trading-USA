import unittest
from datetime import timedelta
from decimal import Decimal

from test_domain import ROOT

from prediction_market.domain import Policy, QuoteSnapshot, Replay
from prediction_market.observations import market_views, observation


class ObservationTests(unittest.TestCase):
    def setUp(self):
        self.replay = Replay.model_validate_json(
            (ROOT / "fixtures/replay.json").read_bytes()
        )
        self.policy = Policy.model_validate_json(
            (ROOT / "config/policy.json").read_bytes()
        )

    def test_complements_and_boundaries(self):
        q = self.replay.quotes[0]
        for i in range(101):
            bid = Decimal(i) / 100
            ask = min(bid + Decimal("0.0001"), Decimal(1))
            quote = QuoteSnapshot.model_validate(
                dict(q.model_dump(), yes_bid=bid, yes_ask=ask)
            )
            obs = observation(q.observed_at, quote, self.policy)
            self.assertTrue(bid <= obs.yes_mid <= ask)
            self.assertEqual(obs.yes_mid + obs.no_mid, 1)
            self.assertEqual(obs.spread_usd, ask - bid)

    def test_snapshot_selection_and_warnings(self):
        views = {v.contract.ticker: v for v in market_views(self.replay, self.policy)}
        self.assertEqual(views["G-PEAK"].forecast.yes_mid, Decimal(".73"))
        self.assertEqual(views["G-RAMP"].forecast.warnings, ["thin_depth"])
        self.assertEqual(views["G-WIND"].forecast.warnings, ["stale_quote"])
        self.assertEqual(views["P-BULK"].forecast.warnings, ["empty_book"])
        self.assertEqual(views["N-MILD"].forecast.quote.volume_contracts, 221)

    def test_late_arrival_and_early_resolution(self):
        q = self.replay.quotes[4]
        late = q.model_copy(
            update={
                "observed_at": q.observed_at + timedelta(minutes=2),
                "available_at": q.available_at + timedelta(hours=1),
            }
        )
        early = self.replay.resolutions[0].model_copy(
            update={"resolved_at": q.observed_at}
        )
        replay = self.replay.model_copy(update={"quotes": [*self.replay.quotes, late]})
        self.assertEqual(market_views(replay, self.policy)[0].forecast.quote, q)
        replay = replay.model_copy(update={"resolutions": [early]})
        view = market_views(replay, self.policy)[0]
        self.assertEqual(view.forecast.warnings, ["already_resolved"])
        self.assertIsNone(view.forecast.quote)
        self.assertTrue(all(x.available_at < early.resolved_at for x in view.history))

    def test_one_sided_and_wide(self):
        q = self.replay.quotes[0]
        one = q.model_copy(update={"yes_bid": None, "bid_depth": Decimal(0)})
        self.assertEqual(
            observation(q.observed_at, one, self.policy).warnings, ["one_sided"]
        )
        wide = q.model_copy(update={"yes_ask": Decimal(1)})
        self.assertIn(
            "wide_spread", observation(q.observed_at, wide, self.policy).warnings
        )
