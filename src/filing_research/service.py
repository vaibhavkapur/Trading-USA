from pathlib import Path

from .corpus import DATA, load_snapshot
from .domain import ResearchError, utc
from .index import Index

SAMPLES = {
    "MRDN": ("meridian.json", "2024-03-15T23:59:59Z"),
    "AAPL": ("apple.json", "2024-11-01T12:00:00Z"),
}


def build_index(identifier, cutoff, snapshot=None):
    if not identifier.strip():
        raise ResearchError("Supply a ticker or CIK")
    if snapshot:
        data = load_snapshot(Path(snapshot))
    else:
        key = identifier.strip().upper()
        for ticker, (filename, _) in SAMPLES.items():
            data = load_snapshot(DATA / filename)
            if key == ticker or (key.isdigit() and key.zfill(10) == data.company.cik):
                break
        else:
            raise ResearchError(
                "Unknown demo company; choose MRDN, AAPL or supply a snapshot"
            )
    if (
        identifier.strip().upper() != data.company.ticker.upper()
        and identifier.strip().zfill(10) != data.company.cik
    ):
        raise ResearchError("Company does not match the selected snapshot")
    return Index(data, utc(cutoff))
