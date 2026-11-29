import json
import unittest
from pathlib import Path

from quantbt.domain import DatasetManifest, ExperimentError, StrategyConfig, stamp

ROOT = Path(__file__).resolve().parents[1]


def inputs():
    return (
        json.loads((ROOT / "config/strategy.json").read_text()),
        json.loads((ROOT / "fixtures/dataset.json").read_text()),
    )


class DomainTests(unittest.TestCase):
    def test_contracts_and_early_close(self):
        cfg, data = inputs()
        self.assertEqual(StrategyConfig.parse(cfg).lookback, 3)
        d = DatasetManifest.parse(data).sessions[8].date
        self.assertEqual(stamp(d, True).isoformat(), "2024-11-29T18:00:00+00:00")

    def test_reject_holiday_and_missing_session(self):
        for d in ("2024-11-28", "2024-11-27"):
            _, data = inputs()
            data["sessions"][8]["date"] = d
            with self.assertRaises(ExperimentError):
                DatasetManifest.parse(data)

    def test_reject_invalid_parameters(self):
        for k, v in (
            ("fee_usd", "NaN"),
            ("fee_usd", 1.0),
            ("lookback", True),
            ("schema_version", 2),
            ("end", "2024-11-28"),
        ):
            cfg, _ = inputs()
            cfg[k] = v
            with self.assertRaises(ValueError):
                StrategyConfig.parse(cfg)

    def test_reject_post_delist_and_unknown_field(self):
        for change in ({"delist_cash": "0"}, {"split_ratio": 2}):
            _, data = inputs()
            data["sessions"][1].update(change)
            with self.assertRaises(ExperimentError):
                DatasetManifest.parse(data)
