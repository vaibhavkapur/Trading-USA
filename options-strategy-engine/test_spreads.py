import unittest
from spreads import vertical


class VerticalTests(unittest.TestCase):
    def test_bounds_and_partial_legs(self):
        spread = vertical()
        pnl = [s["expiry_pnl_cents"] for s in spread["scenarios"]]
        self.assertEqual((-min(pnl), max(pnl)), (17500, 32500))
        self.assertEqual(vertical(short_fills=0)["max_loss_cents"], 27000)
        with self.assertRaises(ValueError):
            vertical(short_fills=2)
