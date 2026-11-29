"""Read-only, single-symbol historical XNAS.ITCH MBP-1 adapter."""

import base64
import csv
import hashlib
import io
import json
import os
from datetime import UTC, datetime
from decimal import Decimal
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .domain import NY, DataError, decode, read_dataset, token
from .storage import staged_directory


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request(endpoint, params, key):
    auth = base64.b64encode(f"{key}:".encode()).decode()
    req = Request(
        f"https://hist.databento.com/v0/{endpoint}",
        data=urlencode(params).encode(),
        headers={"Authorization": f"Basic {auth}"},
    )
    with build_opener(NoRedirect).open(req, timeout=60) as response:
        return response.read()


def convert(records, symbol):
    ordinal = 0
    instrument_id = None
    for row in records:
        identity = (int(row["publisher_id"]), int(row["instrument_id"]))
        if identity[0] != 2 or (instrument_id is not None and identity[1] != instrument_id):
            raise DataError("unexpected publisher or multiple instrument IDs for XNAS.ITCH")
        instrument_id = identity[1]
        common = {
            "schema_version": 1,
            "instrument": symbol,
            "venue": "XNAS",
            "ts_event": int(row["ts_event"]),
            "ts_recv": int(row["ts_recv"]),
            "source_sequence": int(row["sequence"]),
        }
        action = row["action"]
        flags = int(row["flags"])
        if flags & 8:
            raise DataError("inaccurate capture timestamp flagged")
        if action not in ("A", "M", "C", "R", "T", "N"):
            raise DataError(f"unsupported MBP-1 action {action}")
        parts = []
        if flags & 4:
            parts.append(("gap", None))
        if not flags & 4:
            bid, ask = int(row["bid_px_00"]), int(row["ask_px_00"])
            undef = 2**63 - 1
            parts.append(
                (
                    "quote",
                    {
                        "bid": 0 if bid == undef else bid,
                        "ask": 0 if ask == undef else ask,
                        "bid_size": int(row["bid_sz_00"]),
                        "ask_size": int(row["ask_sz_00"]),
                    },
                )
            )
        # An MBP-1 Trade does not modify the book. Its attached BBO can price this print.
        if action == "T":
            side = {"A": "sell", "B": "buy", "N": "unknown"}[row["side"]]
            parts.append(
                ("trade", {"price": int(row["price"]), "size": int(row["size"]), "side": side})
            )
        for kind, payload in parts:
            ordinal += 1
            event = dict(**common, sequence=ordinal, kind=kind, payload=payload)
            decode(event)
            yield event


def fetch(symbol, start, end, budget, output, transport=request):
    token(symbol, "symbol")
    if symbol == "ALL_SYMBOLS":
        raise DataError("one raw symbol is required")
    times = [datetime.fromisoformat(x) for x in (start, end)]
    if any(t.tzinfo is None for t in times):
        raise DataError("include UTC offsets in start and end")
    a, b = (t.astimezone(NY) for t in times)
    if not (
        a.date() == b.date()
        and a.weekday() < 5
        and a.hour * 60 + a.minute >= 570
        and (b.hour < 16 or b.time().isoformat() == "16:00:00")
        and 0 < (b - a).total_seconds() <= 600
    ):
        raise DataError("choose up to ten minutes within a regular session")
    cap = Decimal(budget)
    if not cap.is_finite() or cap < 0:
        raise DataError("budget must be finite and nonnegative")
    key = os.environ.get("DATABENTO_API_KEY")
    if not key:
        raise DataError("historical adapter requires DATABENTO_API_KEY")
    params = {
        "dataset": "XNAS.ITCH",
        "schema": "mbp-1",
        "symbols": symbol,
        "start": start,
        "end": end,
        "stype_in": "raw_symbol",
        "stype_out": "instrument_id",
    }
    with staged_directory(output) as directory:
        estimate = Decimal(
            str(json.loads(transport("metadata.get_cost", params, key), parse_float=Decimal))
        )
        if not estimate.is_finite() or not 0 <= estimate <= cap:
            raise DataError(
                f"historical cost estimate {estimate} exceeds or invalidates budget {cap}"
            )
        raw = transport(
            "timeseries.get_range",
            dict(
                **params, encoding="csv", compression="none", pretty_px="false", pretty_ts="false"
            ),
            key,
        )
        with (directory / "events.jsonl").open("w") as f:
            for event in convert(csv.DictReader(io.StringIO(raw.decode())), symbol):
                f.write(json.dumps(event) + "\n")
        digest = hashlib.sha256((directory / "events.jsonl").read_bytes()).hexdigest()
        provenance = dict(
            **params,
            api_version=0,
            estimate_usd=str(estimate),
            budget_usd=str(cap),
            fetched_utc=datetime.now(UTC).isoformat(),
            raw_sha256=hashlib.sha256(raw).hexdigest(),
        )
        manifest = {
            "schema_version": 1,
            "source": "databento",
            "entitlement": "Account-specific historical data; private use",
            "seed": None,
            "venues": ["XNAS"],
            "sequence_policy": "observed",
            "sha256": digest,
            "provenance": provenance,
        }
        (directory / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
        read_dataset(directory)
