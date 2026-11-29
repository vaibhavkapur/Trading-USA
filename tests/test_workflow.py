import json
from dataclasses import replace
from pathlib import Path

import pytest

from statarb.cli import main
from statarb.config import load_config
from statarb.data import ResearchError, load_tape
from statarb.evaluate import experiment
from statarb.model import screen
from statarb.replay import replay

ROOT = Path(__file__).resolve().parents[1]


def test_offline_cli_matches_committed_trials(tmp_path):
    output = tmp_path / "audit.json"
    args = [
        "--fixtures",
        str(ROOT / "fixtures"),
        "--config",
        str(ROOT / "config/demo.json"),
        "--output",
        str(output),
    ]
    assert main(args) == 0
    first = output.read_bytes()
    assert main(args) == 0 and output.read_bytes() == first
    report = json.loads(first)
    observed = {
        "selected_strategy": report["selected_strategy"],
        "validation_net_cents": report["validation_net_cents"],
        "folds": [
            {
                "role": f["role"],
                "pair": f["model"]["pair"] if f["model"] else None,
                "trials": [t["metrics"] for t in f["trials"]],
            }
            for f in report["folds"]
        ],
    }
    assert observed == json.loads((ROOT / "fixtures/expected.json").read_text())
    assert report["schema_version"] == 1
    for fold in report["folds"]:
        assert fold["formation"][1] < fold["evaluation"][0]
        for trial in fold["trials"]:
            assert len(trial["run"]["days"]) == 60
            for day in trial["run"]["days"]:
                assert day["signal"] is None or day["signal"]["as_of"] < day["close"]


def test_later_prices_cannot_change_earlier_decisions_or_validation_selection():
    cfg = load_config(ROOT / "config/demo.json")
    manifest, tape = load_tape(ROOT / "fixtures")
    original = experiment(manifest, tape, cfg)
    cutoff = len(tape) - 20
    changed = tape[:cutoff] + [
        replace(
            s,
            quotes={
                **s.quotes,
                "ALFA": replace(s.quotes["ALFA"], cents=s.quotes["ALFA"].cents + 700),
            },
        )
        for s in tape[cutoff:]
    ]
    perturbed = experiment(manifest, changed, cfg)
    assert original.selected_strategy == perturbed.selected_strategy
    assert original.folds[:-1] == perturbed.folds[:-1]
    assert original.folds[-1].ridge_fit == perturbed.folds[-1].ridge_fit
    for a, b in zip(original.folds[-1].trials, perturbed.folds[-1].trials, strict=True):
        assert a.run.days[:-20] == b.run.days[:-20]


def test_cash_trials_and_baseline_only():
    cfg = replace(
        load_config(ROOT / "config/demo.json"), ridge_enabled=False, min_correlation=0.999999
    )
    manifest, tape = load_tape(ROOT / "fixtures")
    report = experiment(manifest, tape, cfg)
    assert report.selected_strategy == "baseline"
    for f in report.folds:
        assert f.model is None and f.ridge_fit is None
        assert len(f.trials) == 2
        for t in f.trials:
            assert t.metrics["events"] == {"cash": 60}
            assert t.metrics["net_pnl_interval95_cents"] == (0, 0)


def test_failed_run_preserves_existing_report(tmp_path, capsys):
    output = tmp_path / "report.json"
    output.write_text("previous")
    assert (
        main(
            [
                "--config",
                str(ROOT / "config/demo.json"),
                "--fixtures",
                str(tmp_path),
                "--output",
                str(output),
            ]
        )
        == 2
    )
    assert json.loads(capsys.readouterr().err)["event"] == "experiment_failed"
    assert output.read_text() == "previous"


def test_malformed_windows_fail():
    cfg = load_config(ROOT / "config/demo.json")
    manifest, tape = load_tape(ROOT / "fixtures")
    with pytest.raises(ResearchError, match="entire fixture"):
        experiment(manifest, tape[:-1], cfg)
    train = tape[: cfg.formation]
    _, model = screen(train, cfg)
    with pytest.raises(ResearchError, match="formation timestamp"):
        replay(train, tape[cfg.formation :], replace(model, formed_at=tape[-1].close), cfg)
