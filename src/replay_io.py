"""Validated EMS1 file and process boundaries for the offline replay."""

import hashlib
import json
import re
import subprocess
from datetime import datetime


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def load_file(path):
    data = path.read_bytes()
    return json.loads(data, object_pairs_hook=unique_keys), hashlib.sha256(data).hexdigest()


def fields(obj, names, label):
    expected = set(names.split())
    if not isinstance(obj, dict) or set(obj) != expected:
        raise ValueError(f"{label} requires fields {', '.join(sorted(expected))}")


def integer(value, name, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name} must be an integer in [{low}, {high}]")
    return value


def utc(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", value):
        raise ValueError("expected whole-second UTC timestamp ending in Z")
    return datetime.fromisoformat(value[:-1] + "+00:00")


def parse(config, market, require_profile=True):
    fields(
        config,
        "schema_version parent_id symbol start_utc side shares duration_slots limit_mills "
        "cap_bps pov_bps urgency_bps ttl_slots max_quote_age_s impact_mills fee_mills "
        "profile_asof_utc profile_weights",
        "mandate",
    )
    fields(
        market,
        "schema_version source seed symbol bucket_seconds session_close_utc buckets",
        "market",
    )
    for obj in (config, market):
        integer(obj["schema_version"], "schema_version", 1, 1)
    if not all(
        isinstance(v, str) and v.strip()
        for v in (config["parent_id"], config["symbol"], market["source"])
    ):
        raise ValueError("parent_id, symbol and source must be nonempty strings")
    if market["seed"] is not None:
        integer(market["seed"], "seed", 0, 2**63 - 1)
    if config["symbol"] != market["symbol"] or config["side"] not in ("buy", "sell"):
        raise ValueError("symbol mismatch or invalid side")
    for name, low, high in (
        ("shares", 1, 10**8),
        ("duration_slots", 1, 10000),
        ("ttl_slots", 1, 10000),
        ("cap_bps", 0, 10000),
        ("pov_bps", 0, 10000),
        ("urgency_bps", 0, 10000),
        ("impact_mills", 0, 10**6),
        ("fee_mills", 0, 10**6),
        ("max_quote_age_s", 0, 86400),
    ):
        integer(config[name], name, low, high)
    if config["limit_mills"] is not None:
        integer(config["limit_mills"], "limit_mills", 1, 10**9)
    start = utc(config["start_utc"])
    weights = config["profile_weights"]
    if weights is not None or config["profile_asof_utc"] is not None or require_profile:
        if not isinstance(weights, list) or len(weights) != config["duration_slots"]:
            raise ValueError("VWAP profile requires one weight per mandate slot")
        if utc(config["profile_asof_utc"]) >= start:
            raise ValueError("historical profile must predate arrival")
        if not sum(integer(w, "weight", 0, 10**6) for w in weights):
            raise ValueError("historical profile sums to zero")

    width = integer(market["bucket_seconds"], "bucket_seconds", 1, 86400)

    def slot(timestamp):
        delta = int((utc(timestamp) - start).total_seconds())
        if delta < 0 or delta % width:
            raise ValueError("timestamp outside replay grid")
        return delta // width

    close = slot(market["session_close_utc"])
    horizon = min(config["duration_slots"], close)
    if horizon < 1 or not isinstance(market["buckets"], list):
        raise ValueError("empty trading window or invalid bucket list")
    selected = {}
    previous = -1
    for row in market["buckets"]:
        fields(
            row,
            "utc bid_mills ask_mills traded_mills volume quote_age_s halted kill",
            "bucket",
        )
        i = slot(row["utc"])
        if i <= previous or i > close:
            raise ValueError(f"out-of-order or after-close bucket at slot {i}")
        previous = i
        for name in ("halted", "kill"):
            if type(row[name]) is not bool:
                raise ValueError(f"{name} must be boolean")
        for name in ("bid_mills", "ask_mills", "traded_mills", "volume", "quote_age_s"):
            integer(row[name], name, 0, 10**9)
        if (
            not 0 < row["bid_mills"] <= row["ask_mills"]
            or bool(row["traded_mills"]) != bool(row["volume"])
            or ((row["halted"] or not i) and row["volume"])
        ):
            raise ValueError(f"invalid quote or trade at slot {i}")
        if i <= horizon:
            selected[i] = row
    if 0 not in selected or horizon not in selected:
        raise ValueError("missing arrival or terminal bucket")
    return horizon, selected


def simulate(core, config, strategy, horizon, rows):
    weights = config["profile_weights"] or []
    header = [
        "EMS1",
        config["side"],
        strategy,
        config["shares"],
        config["duration_slots"],
        horizon,
        *(
            config[name]
            for name in (
                "cap_bps",
                "pov_bps",
                "urgency_bps",
                "ttl_slots",
                "max_quote_age_s",
                "impact_mills",
                "fee_mills",
            )
        ),
        config["limit_mills"] or 0,
        len(weights),
        *weights,
    ]
    lines = [" ".join(map(str, header))]
    for i, row in rows.items():
        lines.append(
            " ".join(
                map(
                    str,
                    [
                        i,
                        row["bid_mills"],
                        row["ask_mills"],
                        row["traded_mills"],
                        row["volume"],
                        row["quote_age_s"],
                        int(row["halted"]),
                        int(row["kill"]),
                    ],
                )
            )
        )
    run = subprocess.run([str(core)], input="\n".join(lines) + "\n", capture_output=True, text=True)
    if run.returncode:
        raise ValueError(f"execution core rejected replay: {run.stderr.strip()}")
    return [json.loads(line) for line in run.stdout.splitlines()]
