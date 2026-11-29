"""Versioned audit record and one-factor sensitivity experiments."""

import hashlib
import json
from collections import Counter
from dataclasses import asdict, replace
from datetime import datetime
from decimal import Decimal

from .feed import ZERO, parse_feed, parse_json
from .ledger import run_episode
from .model import BookError, Settings, value


def encode(value):
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, datetime):
        return value.isoformat(timespec="microseconds").replace("+00:00", "Z")
    raise TypeError(type(value).__name__)


def json_text(data):
    return json.dumps(data, default=encode, indent=2, sort_keys=True, allow_nan=False) + "\n"


def summary(results):
    ledgers = [r.settlement for r in results if r.settlement]
    return {
        "episodes": len(results),
        "executed": len(ledgers),
        "converted_units": sum(s.converted_units for s in ledgers),
        "status_counts": dict(Counter(r.attempt.status for r in results)),
        "marked_pnl_usd": sum((s.pnl for s in ledgers), ZERO),
        "settled_pnl_usd": sum((s.pnl for s in ledgers if s.converted_units), ZERO),
        "open_trade_marked_pnl_usd": sum((s.pnl for s in ledgers if not s.converted_units), ZERO),
    }


def experiments(cfg):
    return [
        ("Base case", cfg),
        ("Immediate arrival", replace(cfg, latency_ms=0)),
        ("500 ms arrival", replace(cfg, latency_ms=500)),
        ("10× commission", replace(cfg, fee_per_share_usd=cfg.fee_per_share_usd * 10)),
        (
            "4× slippage" if cfg.slippage_bps * 4 < 10000 else "Slippage at 9999.99 bps",
            replace(
                cfg,
                slippage_bps=cfg.slippage_bps * 4
                if cfg.slippage_bps * 4 < 10000
                else Decimal("9999.99"),
            ),
        ),
        ("No short borrow", replace(cfg, borrowable=())),
    ]


def episode_record(case, result, cfg):
    history = []
    for frame in case.frames:
        row = {"at": frame.at, "version": frame.basket.version}
        try:
            valuation = value(frame, frame.at, cfg)
            row.update(
                valuation=asdict(valuation),
                etf_mid=frame.quotes[frame.basket.etf].mid,
                status="valid",
            )
        except BookError as exc:
            row.update(valuation=None, etf_mid=None, status=exc.reason, detail=exc.detail)
        history.append(row)
    return {**asdict(result), "history": history}


def build_report(feed_path, config_path):
    inputs = {"feed": feed_path.read_bytes(), "config": config_path.read_bytes()}
    provenance, cases = parse_feed(parse_json(inputs["feed"]))
    cfg = Settings.from_dict(parse_json(inputs["config"]))
    results = [run_episode(case, cfg) for case in cases]
    base = summary(results)
    sensitivity = []
    for name, trial in experiments(cfg):
        stats = base if trial == cfg else summary([run_episode(case, trial) for case in cases])
        sensitivity.append({"name": name, "settings": asdict(trial), **stats})
    return {
        "schema_version": 1,
        "simulator_version": "1.0.0",
        "provenance": provenance,
        "inputs_sha256": {
            name: hashlib.sha256(payload).hexdigest() for name, payload in inputs.items()
        },
        "settings": asdict(cfg),
        "summary": base,
        "episodes": [episode_record(case, result, cfg) for case, result in zip(cases, results)],
        "sensitivity": sensitivity,
    }
