import math
import random
import unittest
from dataclasses import replace
from pathlib import Path

from microstructure.domain import MS, USD, MarketEvent, Quote, Settings, Trade, read_dataset
from microstructure.features import replay

ROOT = Path(__file__).resolve().parents[1]
MANIFEST, _ = read_dataset(ROOT / "fixtures")
ONE = replace(MANIFEST, venues=["XNAS"])
CFG = Settings(1, 1000, 2000, [500])
START = 1747056600000000000


def sample(ms, seq, payload):
    kind = "quote" if isinstance(payload, Quote) else "trade"
    return MarketEvent(START + ms * MS, START + ms * MS, "ABC", "XNAS", seq, kind, payload)


class Features(unittest.TestCase):
    def test_golden(self):
        events = [
            sample(0, 1, Quote(99 * USD, 101 * USD, 30, 10)),
            sample(100, 2, Trade(101 * USD, 8, "unknown")),
            sample(200, 3, Trade(100 * USD, 4, "unknown")),
            sample(300, 4, Quote(100 * USD, 102 * USD, 10, 30)),
            sample(1200, 5, Trade(100 * USD, 2, "sell")),
        ]
        rows, _ = replay(events, ONE, CFG)
        q = rows[0]
        self.assertEqual(
            (q.mid_usd, q.spread_usd, q.depth_shares, q.imbalance, q.microprice_usd),
            (100, 2, 40, 0.5, 100.5),
        )
        self.assertEqual(
            (rows[1].side, rows[1].sign_source, rows[1].signed_volume_shares), (1, "quote_rule", 8)
        )
        self.assertEqual((rows[2].side, rows[2].unknown_volume_shares), (None, 4))
        self.assertAlmostEqual(rows[3].realized_volatility, math.log(101 / 100))
        self.assertEqual((rows[4].signed_volume_shares, rows[4].unknown_volume_shares), (-2, 0))
        self.assertIsNone(rows[4].realized_volatility)

    def test_prefix_and_invariants(self):
        rng = random.Random(94)
        events = [
            sample(i, i, Quote(20, 20 + rng.randrange(4), rng.randint(1, 30), rng.randint(1, 30)))
            for i in range(100)
        ]
        rows, _ = replay(events, ONE, CFG)
        self.assertEqual(rows[:47], replay(events[:47], ONE, CFG)[0])
        for event, row in zip(events, rows, strict=True):
            self.assertTrue(-1 <= row.imbalance <= 1)
            self.assertTrue(
                event.payload.bid / USD <= row.microprice_usd <= event.payload.ask / USD
            )
