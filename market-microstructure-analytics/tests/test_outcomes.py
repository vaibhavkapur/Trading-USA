import unittest
from dataclasses import replace

from test_features import CFG, ONE, sample

from microstructure.domain import USD, Quote, Trade
from microstructure.features import replay
from microstructure.outcomes import coverage, label_trades


class Outcomes(unittest.TestCase):
    def test_golden_asof_and_censoring(self):
        events = [
            sample(0, 1, Quote(99 * USD, 101 * USD, 5, 5)),
            sample(100, 2, Trade(101 * USD, 2, "buy")),
            sample(600, 3, Quote(101 * USD, 103 * USD, 5, 5)),
            sample(601, 4, Quote(105 * USD, 107 * USD, 5, 5)),
        ]
        outcomes = label_trades(replay(events, ONE, CFG)[0], [499, 500, 502])
        self.assertEqual([r.markout_bp for r in outcomes], [-100, 100, None])
        self.assertEqual(outcomes[1].effective_spread_bp, 200)
        self.assertEqual(outcomes[2].reason, "outside_observation")
        self.assertEqual(coverage(outcomes)[2]["covered"], 0)

    def test_trade_precedes_same_timestamp_quote(self):
        events = [
            sample(0, 1, Quote(99 * USD, 101 * USD, 5, 5)),
            sample(100, 2, Trade(101 * USD, 2, "unknown")),
            sample(100, 3, Quote(101 * USD, 103 * USD, 5, 5)),
            sample(700, 4, Quote(102 * USD, 104 * USD, 5, 5)),
        ]
        outcome = label_trades(replay(events, ONE, CFG)[0], [500])[0]
        self.assertEqual(
            (outcome.side, outcome.effective_spread_bp, outcome.markout_bp), (1, 200, 100)
        )

    def test_interrupted_then_recovered(self):
        q = Quote(99 * USD, 101 * USD, 1, 1)
        events = [
            sample(0, 1, q),
            sample(100, 2, Trade(100 * USD, 1, "sell")),
            sample(250, 4, q),
            sample(700, 5, q),
        ]
        self.assertEqual(label_trades(replay(events, ONE, CFG)[0], [500])[0].reason, "interrupted")
        events[2] = replace(events[2], sequence=3)
        rows, _ = replay(events, ONE, replace(CFG, max_quote_age_ms=150))
        self.assertEqual(label_trades(rows, [500])[0].reason, "horizon_stale")

    def test_locked_crossed_and_unknown(self):
        events = [
            sample(0, 1, Quote(USD, USD, 2, 2)),
            sample(1, 2, Trade(USD, 1, "unknown")),
            sample(2, 3, Quote(USD + 1, USD, 2, 2)),
            sample(3, 4, Trade(USD, 1, "sell")),
        ]
        rows, _ = replay(events, ONE, CFG)
        self.assertEqual(
            [r.reason for r in label_trades(rows, [1])], ["unknown_sign", "entry_crossed"]
        )
