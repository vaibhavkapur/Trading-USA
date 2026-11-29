"""Atomically publish, verify and reproduce content-addressed local experiments."""

from __future__ import annotations

import errno
import json
import logging
import re
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from .domain import (
    DatasetManifest,
    ExperimentError,
    RunSpec,
    StrategyConfig,
    digest,
    encode,
    load_json,
)
from .engine import evaluate, replay
from .lean import LOCK, PACKAGE, run_lean

ARTIFACTS = (
    "config.json",
    "dataset.json",
    "trades.json",
    "equity.json",
    "benchmark.json",
    "metrics.json",
    "report.md",
)


def specification(engine, config, dataset):
    sources = ["domain.py", "engine.py", "signals.py", "registry.py"]
    if engine == "lean":
        sources.extend(("lean.py", "lean_project/main.py", "lean.lock.json"))
        engine_version = "lean/" + LOCK["build"]
    elif engine == "fixture":
        engine_version = "fixture/1"
    else:
        raise ExperimentError(f"unknown engine: {engine}")
    hashes = {name: digest((PACKAGE / name).read_bytes()) for name in sources}
    return RunSpec(
        1,
        engine_version,
        digest(encode(hashes)),
        hashes["signals.py"],
        digest(encode(config)),
        digest(encode(dataset)),
        config["seed"],
    )


def report(run_id, engine, cfg, data, metrics):
    sharpe = "undefined" if metrics.sharpe is None else f"{metrics.sharpe:.3f}"
    return (
        f"# {cfg.strategy} on {data.symbol}\n\nRun `{run_id}` used engine `{engine}` and covers {cfg.start} through {cfg.end}.\n\n"
        f"- Net return {metrics.net_return:.2%}\n- Maximum drawdown {metrics.max_drawdown:.2%}\n"
        f"- Annualized Sharpe {sharpe}\n- Turnover {metrics.turnover:.3f}×\n- Fees USD {metrics.fees_usd:.2f}\n"
        f"- Buy-and-hold net return {metrics.benchmark_return:.2%}\n- Excess return {metrics.excess_return:.2%}\n"
    ).encode()


def build(engine, config, dataset):
    cfg, data = StrategyConfig.parse(config), DatasetManifest.parse(dataset)
    spec = specification(engine, config, dataset)
    run_id = digest(encode(spec))
    runner = run_lean if engine == "lean" else replay
    result = runner(cfg, data)
    benchmark = (
        result
        if cfg.strategy == "buy_hold"
        else runner(replace(cfg, strategy="buy_hold"), data)
    )
    metrics = evaluate(result, cfg.initial_cash_usd, benchmark.equity[-1].equity_usd)
    files = {
        "config.json": encode(config),
        "dataset.json": encode(dataset),
        "trades.json": encode({"schema_version": 1, "trades": result.trades}),
        "equity.json": encode({"schema_version": 1, "equity": result.equity}),
        "benchmark.json": encode(
            {"schema_version": 1, "strategy": "buy_hold", "equity": benchmark.equity}
        ),
        "metrics.json": encode({"schema_version": 1, "metrics": metrics}),
        "report.md": report(run_id, spec.engine_version, cfg, data, metrics),
    }
    manifest = {
        "schema_version": 1,
        "run_id": run_id,
        "spec": spec,
        "strategy": cfg.strategy,
        "dataset_id": data.dataset_id,
        "start": cfg.start,
        "end": cfg.end,
        "artifacts": {name: digest(contents) for name, contents in files.items()},
    }
    files["manifest.json"] = encode(manifest)
    return run_id, files


def verify(store: Path, run_id: str):
    if not re.fullmatch("[a-f0-9]{64}", run_id):
        raise ExperimentError("run ID must be a full SHA-256 digest")
    path = store / run_id
    m = load_json(path / "manifest.json")
    if (
        not isinstance(m, dict)
        or not isinstance(m.get("artifacts"), dict)
        or not isinstance(m.get("spec"), dict)
        or m.get("schema_version") != 1
        or m.get("run_id") != run_id
        or digest(encode(m.get("spec"))) != run_id
        or set(m.get("artifacts", {})) != set(ARTIFACTS)
    ):
        raise ExperimentError(f"invalid manifest for {run_id}")
    for name, expected in m["artifacts"].items():
        if digest((path / name).read_bytes()) != expected:
            raise ExperimentError(f"checksum mismatch for {run_id}/{name}")
    if (m["artifacts"]["config.json"], m["artifacts"]["dataset.json"]) != (
        m["spec"]["config_sha256"],
        m["spec"]["dataset_sha256"],
    ):
        raise ExperimentError("input snapshots disagree with the run specification")
    config = load_json(path / "config.json")
    dataset = load_json(path / "dataset.json")
    if (m.get("strategy"), m.get("dataset_id"), m.get("start"), m.get("end")) != (
        config["strategy"],
        dataset["dataset_id"],
        config["start"],
        config["end"],
    ):
        raise ExperimentError("manifest metadata disagrees with input snapshots")
    return m


def launch(store, engine, config, dataset):
    run_id, files = build(engine, config, dataset)
    store.mkdir(parents=True, exist_ok=True)
    path = store / run_id
    with TemporaryDirectory(dir=store, prefix=".stage-") as tmp:
        staged = Path(tmp) / "run"
        staged.mkdir()
        for name, contents in files.items():
            (staged / name).write_bytes(contents)
        try:
            staged.rename(path)
            event = "run_published"
        except OSError as exc:
            if exc.errno not in (errno.EEXIST, errno.ENOTEMPTY):
                raise
            event = "run_verified"
            verify(store, run_id)
            if (path / "manifest.json").read_bytes() != files["manifest.json"]:
                raise ExperimentError("same inputs produced different artifacts")
    logging.getLogger("quantbt").info(
        json.dumps({"event": event, "run_id": run_id, "engine": engine})
    )
    return run_id


def reproduce(store, run_id):
    m = verify(store, run_id)
    path = store / run_id
    engine = m["spec"]["engine_version"].split("/")[0]
    config, dataset = load_json(path / "config.json"), load_json(path / "dataset.json")
    if digest(encode(specification(engine, config, dataset))) != run_id:
        raise ExperimentError(
            "engine fingerprint changed; restore the original code and engine"
        )
    return launch(store, engine, config, dataset)
