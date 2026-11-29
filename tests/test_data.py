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


def test_generator_reproduces_committed_bytes(tmp_path):
    from runpy import run_path

    generate = run_path(str(ROOT / "scripts/generate_fixture.py"))["generate"]
    generate(tmp_path)
    for filename in ("manifest.json", "sessions.jsonl"):
        assert (tmp_path / filename).read_bytes() == (ROOT / "fixtures" / filename).read_bytes()


def test_missing_quote_is_rejected_even_with_matching_digest(tmp_path):
    import hashlib

    source = ROOT / "fixtures"
    lines = (source / "sessions.jsonl").read_text().splitlines(keepends=True)
    row = json.loads(lines[1])
    del row["quotes"]["EXIT"]
    lines[1] = json.dumps(row) + "\n"
    tape = "".join(lines).encode()
    manifest = json.loads((source / "manifest.json").read_text())
    manifest["sha256"] = hashlib.sha256(tape).hexdigest()
    (tmp_path / "sessions.jsonl").write_bytes(tape)
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ResearchError, match="missing active quote"):
        load_tape(tmp_path)
