"""Launch the fixed worker with bounded JSON input and no inherited credentials."""

import json
import subprocess
import sys
import tempfile
from dataclasses import asdict
from hashlib import sha256
from importlib import resources

from .domain import ResearchError, RunManifest, canonical, digest, require
from .evidence import replay_dataset, validate_citations


def worker_source():
    return resources.files("research").joinpath("worker.py").read_bytes()


def run_experiment(ticket, evidence, hypothesis):
    validate_citations(ticket, evidence, hypothesis)
    dataset, bars = replay_dataset(ticket)
    require(
        1 <= len(bars) <= 252
        and all(
            type(b[k]) is int and 0 < b[k] <= 10**9 for b in bars for k in ("open_cents", "close_cents")
        ),
        "invalid replay prices or session count",
    )
    spec = asdict(ticket.spec)
    request = canonical(
        {"schema_version": 1, "bars": bars, "eligible": hypothesis.eligible, "spec": spec}
    ).encode()
    require(len(request) <= 65536, "request exceeds worker input limit")
    source = worker_source()
    with tempfile.TemporaryDirectory() as directory:
        try:
            completed = subprocess.run(
                [sys.executable, "-I", "-S", "-c", source.decode()],
                input=request,
                capture_output=True,
                timeout=4,
                env={},
                cwd=directory,
                check=True,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise ResearchError(f"isolated worker failed ({type(exc).__name__})") from exc
    try:
        result = json.loads(completed.stdout)
        require(
            result["schema_version"] == 1 and len(result["ledger"]) == len(bars), "invalid worker response"
        )
        ledger = result["ledger"]
        net = ledger[-1]["equity_cents"] - ticket.spec.capital_cents
    except (KeyError, ValueError, TypeError, IndexError) as exc:
        raise ResearchError("invalid worker response") from exc
    return RunManifest(
        "sales-growth-hold-v1",
        sha256(source).hexdigest(),
        1,
        0,
        spec,
        digest(asdict(hypothesis)),
        asdict(dataset),
        ledger,
        net,
    )
