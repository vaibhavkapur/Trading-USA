from desk.portfolio import valuation
from tests.base import DeskCase


class Valuation(DeskCase):
    def test_available_funds_and_average_cost(self):
        o = self.submit(self.approved(n=3))
        self.assertEqual(
            valuation(self.desk.snapshot())["reserved_cash_cents"], 3 * 10005
        )
        self.step(o)
        state = valuation(self.desk.snapshot())
        self.assertEqual(state["unrealized_cents"], -2)
        self.assertEqual(state["reserved_cash_cents"], 2 * 10005)
        self.cmd("operator", "advance", milliseconds=31000)
        self.assertIsNone(valuation(self.desk.snapshot())["nav_cents"])
