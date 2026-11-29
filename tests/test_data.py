import json
from pathlib import Path

import pytest

from statarb.data import ResearchError, load_tape, snapshot

ROOT = Path(__file__).resolve().parents[1]


def test_membership_and_forward_adjustment():
    _, tape = load_tape(ROOT / "fixtures")
    assert "LATE" not in snapshot(tape[100]).symbols
    assert "EXIT" in snapshot(tape[194]).symbols
    assert "EXIT" not in snapshot(tape[195]).symbols
    assert "EXIT" not in tape[196].quotes
    assert tape[184].quotes["BRAV"].factor == 1
    assert tape[185].quotes["BRAV"].factor == 2
    assert tape[185].quotes["BRAV"].adjusted == tape[185].quotes["BRAV"].cents * 0.02


def test_fixture_integrity(tmp_path):
    manifest = json.loads((ROOT / "fixtures/manifest.json").read_text())
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    (tmp_path / "sessions.jsonl").write_text("{}")
    with pytest.raises(ResearchError, match="checksum"):
        load_tape(tmp_path)
