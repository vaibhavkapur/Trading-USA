import json
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb

from .domain import DataError


@contextmanager
def staged_directory(output: Path):
    if output.exists():
        raise DataError(f"destination exists: {output}; choose a new directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix=".replay-") as scratch:
        staging = Path(scratch) / "data"
        staging.mkdir(mode=0o700)
        yield staging
        staging.rename(output)


def write_parquet(directory, name, columns, rows):
    """Explicit column types also preserve the schema of empty/null-only tables."""
    with duckdb.connect() as db:
        spec = ", ".join(f'"{col}" {dtype}' for col, dtype in columns.items())
        db.execute(f"create table records ({spec})")
        temporary = directory / f"{name}.jsonl"
        with temporary.open("w") as stream:
            for row in rows:
                stream.write(json.dumps(row, allow_nan=False) + "\n")
        if temporary.stat().st_size:
            db.execute(
                "insert into records by name select * from read_json(?, columns=?, format='newline_delimited')",
                [str(temporary), columns],
            )
        db.execute("copy records to ? (format parquet)", [str(directory / f"{name}.parquet")])
        temporary.unlink()


def store_events(directory, events):
    columns = {
        "schema_version": "INTEGER",
        "session": "VARCHAR",
        "ts_event": "BIGINT",
        "ts_recv": "BIGINT",
        "instrument": "VARCHAR",
        "venue": "VARCHAR",
        "sequence": "BIGINT",
        "source_sequence": "BIGINT",
        "kind": "VARCHAR",
        "bid": "BIGINT",
        "ask": "BIGINT",
        "bid_size": "BIGINT",
        "ask_size": "BIGINT",
        "price": "BIGINT",
        "size": "BIGINT",
        "side": "VARCHAR",
    }

    def rows():
        for event in events:
            row = asdict(event)
            payload = row.pop("payload") or {}
            yield {"schema_version": 1, "session": event.session, **row, **payload}

    write_parquet(directory, "events", columns, rows())
