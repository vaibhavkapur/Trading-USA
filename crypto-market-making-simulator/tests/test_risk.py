import random
import unittest

from test_engine import core


class RiskTests(unittest.TestCase):
    def test_deterministic_stress(self):
        rng = random.Random(18)
        events = []
        for i in range(1200):
            mid = 100 + rng.randrange(9)
            events.append(f"{i * 10} book {mid - 1}:2 {mid + 1}:2")
            side = rng.choice(["B", "A"])
            events.append(
                f"{i * 10 + 1} trade {side} {mid + (-1 if side == 'B' else 1)} {rng.randrange(1, 8)}"
            )
        rows = core(events, cap=5)
        orders = {}
        position = 0
        for r in rows:
            kind = r["event"]
            if kind == "quote":
                self.assertNotIn(r["side"], orders)
                orders[r["side"]] = [r["price_ticks"], r["lots"]]
            elif kind == "cancelled":
                del orders[r["side"]]
            elif kind == "fill":
                o = orders[r["side"]]
                o[1] -= r["lots"]
                self.assertGreaterEqual(o[1], 0)
                if not o[1]:
                    del orders[r["side"]]
                position += r["lots"] if r["side"] == "B" else -r["lots"]
                self.assertEqual(position, r["position_lots"])
            if "B" in orders and "A" in orders:
                self.assertLess(orders["B"][0], orders["A"][0])
            self.assertLessEqual(position + orders.get("B", [0, 0])[1], 5)
            self.assertGreaterEqual(position - orders.get("A", [0, 0])[1], -5)
