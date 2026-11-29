import unittest
from decimal import Decimal
from pathlib import Path

from pydantic import ValidationError
from prediction_market.domain import Replay, payout

ROOT = Path(__file__).resolve().parents[1]


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.replay = Replay.model_validate_json(
            (ROOT / "fixtures/replay.json").read_bytes()
        )

    def test_fractional_binary_payoff(self):
        for n in range(101):
            qty = Decimal(n) / 10
            for result in ("yes", "no"):
                self.assertEqual(
                    sum(payout(s, result, qty) for s in ("yes", "no")), qty
                )
                self.assertEqual(payout(result, result, qty), qty)
        self.assertIsNone(payout("yes", "void", Decimal("1")))
        self.assertIsNone(payout("no", "ambiguous", Decimal("1")))

    def test_invalid_catalog(self):
        for key in ("contracts", "resolutions", "quotes"):
            data = self.replay.model_dump()
            data[key].append(data[key][0])
            with self.assertRaises(ValidationError):
                Replay.model_validate(data)

    def test_invalid_sources_and_timezone(self):
        for key, field, value in [
            ("resolutions", "source", "unverified"),
            ("contracts", "event_id", "missing"),
            ("quotes", "observed_at", "2026-01-15T10:00:00"),
            ("quotes", "yes_bid", "1.2"),
            ("quotes", "yes_ask", "0"),
            ("quotes", "bid_depth", "-1"),
        ]:
            data = self.replay.model_dump()
            data[key][0][field] = value
            with self.assertRaises(ValidationError):
                Replay.model_validate(data)
