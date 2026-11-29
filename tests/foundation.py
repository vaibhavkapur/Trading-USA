import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from fixture import sample
from oracle import replay

data = (ROOT / "fixtures/session.bin").read_bytes()
assert data == sample().binary()
assert list(replay(data)) == (ROOT / "fixtures/expected.tsv").read_text().splitlines()
