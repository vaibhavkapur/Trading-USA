from pathlib import Path
from shutil import copytree

import pytest
from conftest import ROOT

from tca.domain import DataError
from tca.ingest import load


@pytest.mark.parametrize(
    ("file", "old", "new", "reason"),
    [
        ("orders.csv", "BUY,100", "BUY,0", "positive"),
        ("orders.csv", "100,USD", "100,EUR", "expected USD"),
        ("orders.csv", "B-V,VWAP", "B-T,VWAP", "duplicate order_id"),
        ("fills.csv", "F2,B-T", "F1,B-T", "duplicate fill_id"),
        ("fills.csv", "F1,B-T", "F1,MISSING", "unknown parent"),
        ("fills.csv", "14:30:10Z", "14:29:59Z", "outside order window"),
        ("fills.csv", "14:30:10Z", "14:30:31Z", "outside order window"),
        ("fills.csv", "10Z,40", "10Z,99", "exceeds order"),
        ("fills.csv", "14:30:10Z", "14:30:10", "offset-aware"),
        ("quotes.csv", "100.02,100.04", "100.05,100.04", "crossed"),
        ("quotes.csv", "14:30:10Z", "14:30:00Z", "duplicate symbol/quote"),
        ("manifest.json", '"schema_version": 1', '"schema_version": 2', "schema_version"),
    ],
)
def test_rejection(tmp_path: Path, file, old, new, reason):
    directory = tmp_path / "inputs"
    copytree(ROOT / "fixtures", directory)
    path = directory / file
    path.write_text(path.read_text().replace(old, new, 1))
    with pytest.raises(DataError, match=reason):
        load(directory, ROOT / "config/replay.json")
