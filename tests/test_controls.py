import tempfile
import unittest
from dataclasses import replace
from decimal import Decimal as D
from pathlib import Path

from test_domain import inputs

from quantbt.domain import DatasetManifest, ExperimentError, StrategyConfig, load_json
from quantbt.engine import replay
from quantbt.walkforward import walk_forward


class ControlTests(unittest.TestCase):
    def test_corporate_actions_accounted_at_effective_time(self):
        cfg, data = inputs()
        cfg = replace(StrategyConfig.parse(cfg), strategy="buy_hold")
        r = replay(cfg, DatasetManifest.parse(data))
        self.assertEqual(r.equity[13].quantity, r.equity[12].quantity * 2)
        self.assertEqual(r.equity[13].cash_usd, r.equity[12].cash_usd)
        self.assertEqual(
            r.equity[15].cash_usd - r.equity[14].cash_usd,
            r.equity[14].quantity * D("0.50"),
        )
        self.assertEqual(r.trades[-1].reason, "delisting")
        self.assertEqual(r.equity[-1].quantity, 0)
        self.assertEqual(
            r.equity[-1].cash_usd,
            r.equity[-2].cash_usd + r.equity[-2].quantity * D("51.50"),
        )

    def test_split_rebases_indicator_history(self):
        cfg, data = inputs()
        data["sessions"] = data["sessions"][:4]
        for row, price in zip(data["sessions"], ("98", "99", "100", "51")):
            row["open"] = row["close"] = price
        data["sessions"][3]["split"] = 2
        data["sessions"].append({"date": "2024-11-22", "open": "51", "close": "51"})
        cfg.update(start="2024-11-21", end="2024-11-22")
        r = replay(StrategyConfig.parse(cfg), DatasetManifest.parse(data))
        self.assertTrue(r.trades[0].quantity > 0)

    def test_budget_and_fold_isolation(self):
        cfg, data = inputs()
        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp)
            with self.assertRaisesRegex(ExperimentError, "budget"):
                walk_forward(store, cfg, data, 7, 4, [2, 3, 4], 8)
            self.assertEqual(list(store.iterdir()), [])
            study = walk_forward(store, cfg, data, 7, 4, [2, 3, 4], 9)
            self.assertEqual(len(study["folds"]), 3)
            fold = study["folds"][0]
            self.assertLess(fold["train_end"], fold["test_start"])
            for candidate in fold["candidates"]:
                saved = load_json(store / candidate["run_id"] / "dataset.json")
                self.assertEqual(saved["sessions"][-1]["date"], fold["train_end"])
            data["sessions"][7]["close"] = "700"
            changed = walk_forward(store, cfg, data, 7, 4, [2, 3, 4], 9)["folds"][0]
            self.assertEqual(changed["candidates"], fold["candidates"])
            self.assertNotEqual(changed["test_run_id"], fold["test_run_id"])
