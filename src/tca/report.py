import csv
import hashlib
import json
import os
import tempfile
from collections import Counter
from dataclasses import asdict, fields
from datetime import datetime
from decimal import Decimal, localcontext
from pathlib import Path
from typing import get_type_hints

import duckdb

from . import SCHEMA_VERSION
from .attribution import AttributionBucket, attribution
from .costs import Analysis, ExecutionCost, FillCost, Markout
from .dashboard import dashboard
from .domain import DataError
from .ingest import Replay

TABLES = {
    "orders": ExecutionCost,
    "fills": FillCost,
    "markouts": Markout,
    "attribution": AttributionBucket,
}


def serial(value):
    if isinstance(value, Decimal):
        with localcontext() as ctx:
            ctx.prec = 64
            # Prices, quantities and ledger components are exact through 13 places.
            if value.as_tuple().exponent < -13:
                value = value.quantize(Decimal("0.0000000000001"))
            return format(value, "f")
    if isinstance(value, datetime):
        return value.isoformat().replace("+00:00", "Z")
    raise TypeError(f"unsupported value {type(value)}")


def encode(value):
    return json.dumps(value, default=serial, indent=2, sort_keys=True, allow_nan=False) + "\n"


def make_report(replay: Replay, result: Analysis) -> dict:
    counts = Counter(o.metric for o in result.observations)
    missing = Counter(o.metric for o in result.observations if o.benchmark.flag)
    covered = sum(o.shortfall_usd is not None for o in result.orders)
    coverage = {
        key: {"covered": count - missing[key], "eligible": count} for key, count in counts.items()
    }
    coverage["shortfall"] = {"covered": covered, "eligible": len(result.orders)}
    return {
        "schema_version": SCHEMA_VERSION,
        "currency": "USD",
        "manifest": replay.manifest,
        "settings": asdict(replay.settings),
        "input_sha256": replay.hashes,
        "orders": [asdict(o) for o in result.orders],
        "fills": [asdict(f) for f in result.fills],
        "markouts": [asdict(m) for m in result.markouts],
        "attribution": [asdict(b) for b in attribution(result)],
        "coverage": coverage,
        "observations": [asdict(o) for o in result.observations],
    }


def export_tables(folder: Path, report: dict) -> None:
    with duckdb.connect(":memory:", config={"threads": "1"}) as db:
        db.execute("SET TimeZone='UTC'")
        for name, model in TABLES.items():
            filename = folder / f"{name}.csv"
            columns = [f.name for f in fields(model)]
            with filename.open("w", newline="", encoding="utf-8") as output:
                writer = csv.DictWriter(output, fieldnames=columns)
                writer.writeheader()
                for row in report[name]:
                    writer.writerow(row)
            types = {}
            for field, hint in get_type_hints(model).items():
                if hint in (Decimal, Decimal | None):
                    types[field] = "DECIMAL(38,13)"
                elif hint in (datetime, datetime | None):
                    types[field] = "TIMESTAMPTZ"
                elif hint is int:
                    types[field] = "BIGINT"
                else:
                    types[field] = "VARCHAR"
            relation = db.read_csv(
                str(filename),
                columns=types,
                header=True,
                auto_detect=False,
                delimiter=",",
                quotechar='"',
                escapechar='"',
            )
            relation.write_parquet(str(folder / f"{name}.parquet"), compression="zstd")


def publish(directory: Path, report: dict) -> Path:
    directory.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory.parent) as scratch:
        folder = Path(scratch) / "bundle"
        folder.mkdir()
        payload = encode(report)
        portable = json.loads(payload)
        (folder / "report.json").write_text(payload, encoding="utf-8")
        export_tables(folder, portable)
        (folder / "index.html").write_text(dashboard(portable), encoding="utf-8")
        checksums = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()}
        (folder / "checksums.json").write_text(encode(checksums), encoding="utf-8")
        try:
            if directory.exists():
                raise FileExistsError
            os.rename(folder, directory)
        except OSError:
            if not directory.is_dir():
                raise
            for name, checksum in checksums.items():
                path = directory / name
                if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != checksum:
                    raise DataError(f"output differs at {path}; select a fresh --output")
            if (directory / "checksums.json").read_bytes() != (
                folder / "checksums.json"
            ).read_bytes():
                raise DataError("existing checksums differ; select a fresh --output")
    return directory / "index.html"
