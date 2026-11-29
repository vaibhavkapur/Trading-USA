"""Command line entry point. Machine-readable output and structured errors."""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
from pathlib import Path

from .domain import STRATEGIES, encode, load_json
from .registry import launch, reproduce, verify


def main(argv=None):
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    p = argparse.ArgumentParser(prog="quantbt")
    p.add_argument("--store", type=Path, default=Path("runs"))
    sub = p.add_subparsers(dest="action", required=True)
    for name in ("run", "demo", "walk-forward"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--config", type=Path, default=Path("config/strategy.json"))
        cmd.add_argument("--dataset", type=Path, default=Path("fixtures/dataset.json"))
        cmd.add_argument("--engine", choices=("fixture", "lean"), default="fixture")
        if name == "walk-forward":
            cmd.add_argument("--train", type=int, default=7)
            cmd.add_argument("--test", type=int, default=4)
            cmd.add_argument("--budget", type=int, default=9)
            cmd.add_argument("--lookbacks", type=int, nargs="+", default=[2, 3, 4])
    sub.add_parser("list")
    for name in ("inspect", "reproduce"):
        sub.add_parser(name).add_argument("run_id")
    args = p.parse_args(argv)
    store = args.store
    try:
        if args.action == "list":
            out = [
                verify(store, path.name)
                for path in sorted(store.glob("*"))
                if re.fullmatch("[a-f0-9]{64}", path.name)
            ]
        elif args.action == "inspect":
            out = verify(store, args.run_id)
        elif args.action == "reproduce":
            out = {"reproduced": reproduce(store, args.run_id)}
        else:
            cfg, data = load_json(args.config), load_json(args.dataset)
            if args.action == "walk-forward":
                from .walkforward import walk_forward

                out = walk_forward(
                    store,
                    cfg,
                    data,
                    args.train,
                    args.test,
                    args.lookbacks,
                    args.budget,
                    args.engine,
                )
            elif args.action == "demo":
                rows = []
                for strategy in STRATEGIES:
                    rid = launch(
                        store, args.engine, {**cfg, "strategy": strategy}, data
                    )
                    metrics = load_json(store / rid / "metrics.json")["metrics"]
                    rows.append(
                        {
                            "strategy": strategy,
                            "run_id": rid,
                            "net_return": metrics["net_return"],
                            "max_drawdown": metrics["max_drawdown"],
                        }
                    )
                out = {
                    "comparison": rows,
                    "reproduced": reproduce(store, rows[0]["run_id"]),
                    "manifest": str(store / rows[0]["run_id"] / "manifest.json"),
                }
            else:
                out = {"run_id": launch(store, args.engine, cfg, data)}
        sys.stdout.buffer.write(encode(out))
        return 0
    except (OSError, ValueError, KeyError, ArithmeticError) as exc:
        print(
            json.dumps(
                {
                    "event": "experiment_failed",
                    "command": args.action,
                    "message": str(exc),
                }
            ),
            file=sys.stderr,
        )
        return 1
