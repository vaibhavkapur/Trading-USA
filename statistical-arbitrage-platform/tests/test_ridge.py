from pathlib import Path

import pytest

from statarb.config import load_config
from statarb.data import ResearchError, load_tape
from statarb.model import screen
from statarb.ridge import fit_ridge, training_rows

ROOT = Path(__file__).resolve().parents[1]


def test_labels_follow_execution_and_never_cross_formation_boundary():
    cfg = load_config(ROOT / "config/demo.json")
    _, tape = load_tape(ROOT / "fixtures")
    train = tape[: cfg.formation]
    _, model = screen(train, cfg)
    rows = training_rows(train, model, cfg)
    assert all(r.as_of < r.label_start < r.label_end <= model.formed_at for r in rows)
    final = rows[-1]
    assert final.label_end == train[-1].close
    assert final.as_of == train[-cfg.horizon - 2].close
    assert final.change == model.spread(train[-1]) - model.spread(train[-cfg.horizon - 1])
    fit = fit_ridge(train, model, cfg)
    assert fit.n_labels == len(rows) and fit.last_label_end < tape[cfg.formation].close
    with pytest.raises(ResearchError, match="label window"):
        training_rows(tape[: cfg.formation + 1], model, cfg)
