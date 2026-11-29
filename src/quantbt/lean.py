"""Translate eligible raw sessions to native LEAN equity minute subscriptions."""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from .domain import NY, D, EquityPoint, ExperimentError, Trade, encode, load_json, stamp
from .engine import Result, window

PACKAGE = Path(__file__).parent
LOCK = load_json(PACKAGE / "lean.lock.json")


def prepare(root, cfg, data):
    bars = window(cfg, data)
    if any(s.split != 1 or s.dividend or s.delist_cash is not None for s in bars):
        raise ExperimentError(
            "native LEAN fixture export supports action-free windows; use config/lean-smoke.json"
        )
    algo, usa, results = root / "algorithm", root / "usa", root / "results"
    ticker = data.symbol.lower()
    minute = usa / "minute" / ticker
    for folder in (algo, minute, usa / "map_files", usa / "factor_files", results):
        folder.mkdir(parents=True)
    shutil.copyfile(PACKAGE / "lean_project/main.py", algo / "main.py")
    shutil.copyfile(PACKAGE / "signals.py", algo / "signals.py")
    (algo / "input.json").write_bytes(
        encode(
            {**json.loads(encode(cfg)), "symbol": data.symbol, "first": bars[0].date}
        )
    )
    (usa / "map_files" / f"{ticker}.csv").write_text(
        f"19980101,{ticker},N\n20501231,{ticker},N\n"
    )
    (usa / "factor_files" / f"{ticker}.csv").write_text(
        "19980101,1,1,1\n20501231,1,1,1\n"
    )
    for s in bars:
        key = s.date.strftime("%Y%m%d")
        end = stamp(s.date, True).astimezone(NY)
        # Minute bar timestamps are exchange-local milliseconds since midnight.
        closing_hour = end.hour
        rows = []
        for ms, price in (
            (34200000, s.open),
            ((closing_hour * 60 - 1) * 60000, s.close),
        ):
            raw = int(price * 10000)
            rows.append(f"{ms},{raw},{raw},{raw},{raw},100000")
        with ZipFile(minute / f"{key}_trade.zip", "w") as z:
            z.writestr(f"{key}_{ticker}_minute_trade.csv", "\n".join(rows) + "\n")
    return bars


def utc(s):
    t = datetime.fromisoformat(s)
    return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)


def run_lean(cfg, data):
    with TemporaryDirectory(prefix="quantbt-lean-") as tmp:
        root = Path(tmp).resolve()
        bars = prepare(root, cfg, data)
        command = [
            "docker",
            "run",
            "--rm",
            "--pull=never",
            "--network=none",
            "-v",
            f"{root}/algorithm:/Algorithm:ro",
            "-v",
            f"{root}/usa:/Lean/Data/equity/usa:ro",
            "-v",
            f"{root}/results:/Results",
            LOCK["image"],
            "--environment",
            "backtesting",
            "--algorithm-type-name",
            "FixtureAlgorithm",
            "--algorithm-language",
            "Python",
            "--algorithm-location",
            "/Algorithm/main.py",
            "--data-folder",
            "/Lean/Data",
            "--results-destination-folder",
            "/Results",
            "--close-automatically",
            "true",
        ]
        try:
            proc = subprocess.run(
                command, check=False, capture_output=True, text=True, timeout=240
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ExperimentError(
                f"unable to launch pinned LEAN container: {exc}"
            ) from exc
        result = root / "results/normalized.json"
        if proc.returncode or not result.is_file() or "Runtime Error:" in proc.stdout:
            raise ExperimentError(
                f"LEAN failed; check Docker and the pinned image. Launcher output: {(proc.stdout + proc.stderr)[-4000:]}"
            )
        out = load_json(result)
        points = tuple(
            EquityPoint(
                utc(p["timestamp_utc"]),
                D(p["cash_usd"]),
                p["quantity"],
                D(p["equity_usd"]),
            )
            for p in out["equity"]
        )
        if [p.timestamp_utc for p in points] != [
            stamp(s.date, True) for s in bars if s.date >= cfg.start
        ]:
            raise ExperimentError(
                "LEAN produced incomplete or unexpected close observations"
            )
        trades = tuple(
            Trade(
                utc(t["signal_utc"]),
                utc(t["fill_utc"]),
                t["quantity"],
                D(t["price_usd"]),
                D(t["fee_usd"]),
                t["reason"],
            )
            for t in out["trades"]
        )
        return Result(trades, points)
