from pathlib import Path

import pytest

from tca.ingest import load

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def replay():
    return load(ROOT / "fixtures", ROOT / "config/replay.json")
