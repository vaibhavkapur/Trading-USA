from pathlib import Path

from statarb.config import load_config
from statarb.data import load_tape
from statarb.model import screen, zscore

ROOT = Path(__file__).resolve().parents[1]


def test_cointegration_and_nonstationary_control():
    cfg = load_config(ROOT / "config/demo.json")
    _, tape = load_tape(ROOT / "fixtures")
    candidates, model = screen(tape[: cfg.formation], cfg)
    by_pair = {c.pair: c for c in candidates}
    assert model.pair == ("ALFA", "BRAV")
    assert abs(model.hedge - 1.3) < 0.15
    control = by_pair["BRAV", "CORR"]
    assert control.correlation >= cfg.min_correlation
    assert control.decision == "failed_cointegration"
    assert by_pair["ALFA", "LATE"].decision == "insufficient_history"
    assert by_pair[model.pair].adjusted_pvalue == by_pair[model.pair].eg_pvalue * len(candidates)


def test_score_uses_only_preceding_window():
    assert zscore(5, [999, 1, 3], 2) == 3
    assert zscore(5, [1, 1], 2) is None
