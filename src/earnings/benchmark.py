"""Exact multiset scoring against independently specified synthetic annotations."""

import json
import platform
from collections import Counter
from pathlib import Path
from time import perf_counter

from .domain import VERSION, DataError, number
from .extract import extract
from .feed import read_feed

COLUMNS = [
    "filing",
    "metric",
    "period",
    "basis",
    "duration",
    "unit",
    "share_index",
    "value",
    "high",
    "anchor",
    "context",
    "quote",
]


def predictions(feed):
    for event in feed.events:
        d = extract(feed, event)
        for f in d.facts:
            c = f.sources[0]
            yield (
                c.filing,
                f.metric,
                str(f.period),
                f.basis,
                f.duration,
                f.unit,
                f.share_index,
                f.value,
                None,
                c.anchor,
                c.context,
                c.quote,
            )
        for g in d.guidance:
            c = g.source
            yield (
                c.filing,
                g.metric,
                g.target,
                g.basis,
                "guidance",
                "USD",
                None,
                g.low,
                g.high,
                c.anchor,
                c.context,
                c.quote,
            )


def exact_score(expected, actual):
    hit = sum((Counter(expected) & Counter(actual)).values())
    return {
        "matched": hit,
        "expected": len(expected),
        "predicted": len(actual),
        "precision": hit / len(actual) if actual else 0.0,
        "recall": hit / len(expected) if expected else 0.0,
    }


def benchmark(root: Path):
    feed = read_feed(root)
    try:
        labels = json.loads((root / "labels.json").read_text(encoding="utf-8"))
        if (
            labels["schema_version"] != VERSION
            or labels["columns"] != COLUMNS
            or not labels["labels"]
        ):
            raise DataError("invalid benchmark schema or empty labels")
        expected = []
        for row in labels["labels"]:
            if len(row) != len(COLUMNS):
                raise DataError("invalid label width")
            expected.append(
                tuple(
                    number(v) if 6 <= i <= 8 and v is not None else v for i, v in enumerate(row)
                )
            )
    except (ValueError, KeyError, TypeError, OSError) as exc:
        raise DataError(f"invalid benchmark labels: {exc}") from exc
    start = perf_counter()
    actual = list(predictions(feed))
    elapsed = perf_counter() - start
    return {
        "schema_version": VERSION,
        "dataset": feed.ticker,
        "filings": len(feed.events),
        "extraction": exact_score([r[:9] for r in expected], [r[:9] for r in actual]),
        "cited_extraction": exact_score(expected, actual),
        "elapsed_ms": round(elapsed * 1000, 3),
        "runtime": platform.python_version(),
        "machine": platform.machine(),
        "system": platform.system(),
    }
