import unittest
from decimal import Decimal as D

from mm.feeds import Decoder, FeedError, Instrument, Trade, subscription


class FeedTests(unittest.TestCase):
    def setUp(self):
        self.grid = Instrument(D("0.1"), D("0.001"))

    def test_exact_units(self):
        self.assertEqual(self.grid.units("0.1000", self.grid.lot), 100)
        for v in ["1.0001", "NaN", "-1", "1e999"]:
            with self.assertRaises(FeedError):
                self.grid.units(v, self.grid.lot)

    def test_taker_vs_maker(self):
        row = dict(price="10", qty="0.004", symbol="BTC/USD", side="buy")
        kraken = Decoder("kraken", self.grid)
        self.assertEqual(
            kraken.decode(dict(channel="trade", type="update", data=[row])), [Trade("A", 100, 4)]
        )
        row = dict(price="10", size="0.004", product_id="BTC-USD", side="SELL")
        cb = Decoder("coinbase", self.grid)
        self.assertEqual(
            cb.decode(
                dict(
                    channel="market_trades",
                    sequence_num=0,
                    events=[dict(type="update", trades=[row])],
                )
            ),
            [Trade("A", 100, 4)],
        )

    def test_public_subscriptions(self):
        for venue in ["coinbase", "kraken"]:
            url, messages = subscription(venue)
            self.assertTrue(url.startswith("wss://"))
            self.assertTrue(all(m.get("type", m.get("method")) == "subscribe" for m in messages))
