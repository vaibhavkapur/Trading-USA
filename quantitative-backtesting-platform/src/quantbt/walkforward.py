"""Expanding-window selection with bounded evaluations and disjoint test folds."""

from decimal import Decimal

from .domain import DatasetManifest, ExperimentError, StrategyConfig, integer, load_json
from .engine import window
from .registry import launch


def through(dataset, cutoff):
    return {
        **dataset,
        "sessions": [s for s in dataset["sessions"] if s["date"] <= cutoff],
    }


def walk_forward(
    store, config, dataset, train, test, lookbacks, budget, engine="fixture"
):
    cfg = StrategyConfig.parse(config)
    data = DatasetManifest.parse(dataset)
    dates = [s.date.isoformat() for s in window(cfg, data) if s.date >= cfg.start]
    integer(train, "train", 2, len(dates))
    integer(test, "test", 1, len(dates))
    integer(budget, "budget", 1, 10000)
    candidates = sorted({integer(n, "lookback", 2, 252) for n in lookbacks})
    if cfg.strategy == "buy_hold" or not candidates:
        raise ExperimentError(
            "lookback search requires a parameterized strategy and at least one candidate"
        )
    folds = range(train, len(dates) - test + 1, test)
    required = len(folds) * len(candidates)
    if not required or required > budget:
        raise ExperimentError(
            f"search needs {required} training evaluations and at least one full test fold; budget is {budget}"
        )
    rows = []
    for cut in folds:
        train_end = dates[cut - 1]
        train_data = through(dataset, train_end)
        scores = []
        for lookback in candidates:
            params = {**config, "end": train_end, "lookback": lookback}
            rid = launch(store, engine, params, train_data)
            score = load_json(store / rid / "metrics.json")["metrics"]["net_return"]
            scores.append({"lookback": lookback, "run_id": rid, "net_return": score})
        chosen = max(scores, key=lambda s: (Decimal(s["net_return"]), -s["lookback"]))[
            "lookback"
        ]
        test_start, test_end = dates[cut], dates[cut + test - 1]
        params = {**config, "start": test_start, "end": test_end, "lookback": chosen}
        rid = launch(store, engine, params, through(dataset, test_end))
        rows.append(
            {
                "train_start": dates[0],
                "train_end": train_end,
                "candidates": scores,
                "selected_lookback": chosen,
                "test_start": test_start,
                "test_end": test_end,
                "test_run_id": rid,
                "test_metrics": load_json(store / rid / "metrics.json")["metrics"],
            }
        )
    return {
        "schema_version": 1,
        "engine": engine,
        "selection": "highest training net return, then smallest lookback",
        "budget": budget,
        "training_evaluations": required,
        "unused_trailing_sessions": (len(dates) - train) % test,
        "folds": rows,
    }
