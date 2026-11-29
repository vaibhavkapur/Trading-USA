import hashlib
import json
import platform
import time
from collections import Counter
from dataclasses import asdict, fields
from pathlib import Path
from typing import get_args

import duckdb

from . import VERSION
from .domain import Settings, read_dataset
from .features import QualityIssue, WindowFeatures, replay
from .outcomes import TradeOutcome, coverage, label_trades
from .report import dashboard
from .storage import staged_directory, store_events, write_parquet


def json_file(path, data):
    path.write_text(json.dumps(data, sort_keys=True, indent=2, allow_nan=False) + "\n")


def store_records(directory, name, contract, rows):
    types = {int: "BIGINT", str: "VARCHAR", float: "DOUBLE"}
    columns = {"schema_version": "INTEGER"}
    for field in fields(contract):
        dtype = get_args(field.type) or (field.type,)
        columns[field.name] = types[dtype[0]]
    write_parquet(directory, name, columns, ({"schema_version": 1, **asdict(row)} for row in rows))


def run(dataset: Path, config: Path, output: Path):
    timings = {}
    start = time.perf_counter()
    manifest, events = read_dataset(dataset)
    settings = Settings(**json.loads(config.read_text()))
    timings["decode_sort"] = time.perf_counter() - start
    with staged_directory(output) as directory:
        then = time.perf_counter()
        rows, issues = replay(events, manifest, settings)
        timings["features"] = time.perf_counter() - then
        then = time.perf_counter()
        labels = label_trades(rows, settings.horizons_ms)
        summary = coverage(labels)
        timings["outcomes"] = time.perf_counter() - then
        then = time.perf_counter()
        store_events(directory, events)
        store_records(directory, "features", WindowFeatures, rows)
        store_records(directory, "outcomes", TradeOutcome, labels)
        store_records(directory, "quality", QualityIssue, issues)
        counts = {
            "events": len(events),
            "features": len(rows),
            "outcomes": len(labels),
            "quality_issues": len(issues),
        }
        json_file(
            directory / "summary.json",
            {
                "schema_version": 1,
                "counts": counts,
                "coverage": summary,
                "quality": dict(sorted(Counter(q.reason for q in issues).items())),
            },
        )
        dashboard(directory / "dashboard.html", rows, summary, manifest, settings)
        timings["storage_and_report"] = time.perf_counter() - then
        runtime = {
            "python": platform.python_version(),
            "duckdb": duckdb.__version__,
            "application": VERSION,
        }
        lineage = {
            "schema_version": 1,
            "dataset": asdict(manifest),
            "settings": asdict(settings),
            "runtime": runtime,
            "first_event_ns": events[0].ts_event,
            "last_event_ns": events[-1].ts_event,
            "artifacts": {
                p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(directory.iterdir())
            },
        }
        json_file(directory / "lineage.json", lineage)
        json_file(
            directory / "profile.json",
            {
                "schema_version": 1,
                "seconds": timings,
                "elapsed_seconds": time.perf_counter() - start,
                "events": len(events),
                "runtime": runtime,
            },
        )
    return counts
