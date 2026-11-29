"""Read the local accession index in publication order."""

import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Tuple

from .domain import VERSION, DataError, EarningsEvent, Quarter, utc


@dataclass(frozen=True)
class Feed:
    root: Path
    issuer: str
    ticker: str
    year_end: int
    provenance: str
    events: Tuple[EarningsEvent, ...]


def read_feed(root: Path) -> Feed:
    try:
        data = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        if data["schema_version"] != VERSION:
            raise DataError("unsupported manifest version")
        month = data["fiscal_year_end_month"]
        if type(month) is not int or not 1 <= month <= 12:
            raise DataError("invalid fiscal year end")
        for field in ("ticker", "issuer", "provenance"):
            if not isinstance(data[field], str) or not data[field].strip():
                raise DataError(f"missing or invalid {field}")
        if not isinstance(data["filings"], list):
            raise DataError("filings must be an array")
        events = []
        for item in data["filings"]:
            accession, file = item["id"], item["file"]
            if not re.fullmatch(r"[a-z0-9-]+", accession) or file != accession + ".html":
                raise DataError("invalid accession or document path")
            filed_at = utc(item["filed_at"])
            period_end = date.fromisoformat(item["period_end"])
            if filed_at.date() < period_end:
                raise DataError(f"{accession} precedes its reporting period end")
            events.append(
                EarningsEvent(
                    accession,
                    item["form"],
                    filed_at,
                    Quarter.ending(period_end, month),
                    file,
                    item.get("amends"),
                )
            )
        events.sort(key=lambda e: (e.filed_at, e.id))
        seen = {}
        times = set()
        superseded = set()
        for e in events:
            if (
                e.form not in {"8-K", "10-Q", "8-K/A", "10-Q/A"}
                or e.id in seen
                or e.filed_at in times
            ):
                raise DataError(f"duplicate or unsupported filing: {e.id}")
            if e.form.endswith("/A") or e.amends is not None:
                parent = seen.get(e.amends)
                if (
                    not parent
                    or e.amends in superseded
                    or e.form != parent.form.split("/")[0] + "/A"
                    or e.period != parent.period
                ):
                    raise DataError(f"invalid amendment chain: {e.id}")
                superseded.add(e.amends)
            seen[e.id] = e
            times.add(e.filed_at)
        return Feed(
            root, data["issuer"], data["ticker"], month, data["provenance"], tuple(events)
        )
    except DataError:
        raise
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise DataError(f"invalid manifest at {root}: {exc}") from exc
