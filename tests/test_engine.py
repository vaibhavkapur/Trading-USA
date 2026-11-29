import unittest
from dataclasses import replace
from decimal import Decimal as D

from test_domain import inputs

from quantbt.domain import DatasetManifest, StrategyConfig
from quantbt.engine import evaluate, replay
from quantbt.signals import target


class EngineTests(unittest.TestCase):
    def setUp(self):
        cfg, data = inputs()
        self.cfg = StrategyConfig.parse(cfg)
        self.data = DatasetManifest.parse(data)

    def test_hand_computed_fill_and_fee(self):
        cfg = replace(
            self.cfg,
            strategy="buy_hold",
            initial_cash_usd=D(1000),
            slippage_bps=100,
            end=self.data.sessions[1].date,
        )
        result = replay(cfg, self.data)
        (t,) = result.trades
        self.assertEqual((t.quantity, t.price_usd, t.fee_usd), (9, D("102.01"), 1))
        self.assertLess(t.signal_utc, t.fill_utc)
        self.assertEqual(
            (result.equity[-1].cash_usd, result.equity[-1].equity_usd),
            (D("80.91"), D("998.91")),
        )
        metrics = evaluate(result, D(1000), D(1000))
        self.assertEqual(
            (metrics.net_return, metrics.max_drawdown), (D("-0.00109"), D("0.00109"))
        )

    def test_signal_rules_and_warmup(self):
        p = list(map(D, [10, 11, 8]))
        self.assertFalse(target("moving_average", p, 3, 100, False))
        self.assertTrue(target("mean_reversion", p, 3, 100, False))
        r = replay(replace(self.cfg, start=self.data.sessions[2].date), self.data)
        self.assertEqual(r.equity[0].quantity, 0)
        self.assertEqual(r.trades[0].signal_utc, r.equity[0].timestamp_utc)

    def test_no_future_influence(self):
        for end in range(1, len(self.data.sessions)):
            short = replay(
                replace(self.cfg, end=self.data.sessions[end].date), self.data
            )
            full = replay(self.cfg, self.data)
            self.assertEqual(short.equity, full.equity[: end + 1])
            self.assertEqual(
                short.trades,
                tuple(
                    t
                    for t in full.trades
                    if t.fill_utc <= short.equity[-1].timestamp_utc
                ),
            )

    def test_flat_account_and_undefined_sharpe(self):
        cfg = replace(self.cfg, initial_cash_usd=D("0.01"))
        result = replay(cfg, self.data)
        self.assertEqual(result.trades, ())
        metrics = evaluate(result, cfg.initial_cash_usd, cfg.initial_cash_usd)
        self.assertIsNone(metrics.sharpe)
        self.assertEqual(
            (metrics.turnover, metrics.net_return, metrics.max_drawdown), (0, 0, 0)
        )
