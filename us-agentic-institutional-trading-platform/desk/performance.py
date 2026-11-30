"""Measured local boundaries. Native parser and book samples come from the sibling benchmark."""

import json
import platform
import shutil
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from .adapters import ITCH, RISK
from .common import ACCOUNT, HOME, MONOREPO, START_MS, require, worker
from .service import Desk


def distribution(fn, reps):
    for _ in range(3):
        fn()
    values = []
    for _ in range(reps):
        t = perf_counter_ns()
        fn()
        values.append(perf_counter_ns() - t)
    values.sort()
    return {
        "samples": reps,
        "warmup": 3,
        "p50_ns": values[(reps - 1) // 2],
        "p95_ns": values[(reps * 95 - 1) // 100],
        "p99_ns": values[(reps * 99 - 1) // 100],
        "operations_per_second": round(reps * 1e9 / sum(values), 2),
    }


def concurrent_submissions(directory, workers):
    # Warm process and libraries first, then time only submissions to one account.
    desk = Desk(directory)
    item = dict(
        symbol="ALFA", side="buy", quantity=1, limit_cents=10003, algorithm="TWAP"
    )

    def approval(i):
        p = desk.command("proposer", "propose", {"orders": [item]}, f"p-{i}")
        desk.command(
            "approver",
            "approve",
            dict(proposal_id=p["id"], proposal_hash=p["proposal_hash"]),
            f"a-{i}",
        )
        return dict(approval_id=p["id"], proposal_hash=p["proposal_hash"])

    requests = [approval(i) for i in range(17)]

    def submit(body):
        result = desk.command("operator", "submit", body, body["approval_id"])
        return result["orders"][0]["state"]

    submit(requests.pop())
    with ThreadPoolExecutor(max_workers=workers) as pool:
        start = perf_counter_ns()
        states = list(pool.map(submit, requests))
        elapsed = perf_counter_ns() - start
    return dict(
        workers=workers,
        commands=len(states),
        warmup=1,
        elapsed_ns=elapsed,
        orders_per_second=round(len(states) * 1e9 / elapsed, 2),
        rejects=states.count("RISK_REJECTED"),
    )


def benchmark():
    binary = ["build/itch-bench", "fixtures/session.bin"]
    worker(ITCH, [*binary, "10"])
    raw = worker(ITCH, [*binary, "1000"])
    header, *lines = raw.splitlines()
    native = {}
    for line in lines[:2]:
        stage, *values = line.split("\t")
        native[stage] = dict(zip(header.split("\t")[1:], map(int, values)))
    with TemporaryDirectory() as tmp:
        counter = 0

        def lifecycle():
            nonlocal counter
            counter += 1
            desk = Desk(Path(tmp) / str(counter))
            item = dict(
                symbol="ALFA",
                side="buy",
                quantity=1,
                limit_cents=10003,
                algorithm="TWAP",
            )
            p = desk.command("proposer", "propose", dict(orders=[item]), "ticket")
            desk.command(
                "approver",
                "approve",
                dict(proposal_id=p["id"], proposal_hash=p["proposal_hash"]),
                "review",
            )
            o = desk.command(
                "operator",
                "submit",
                dict(approval_id=p["id"], proposal_hash=p["proposal_hash"]),
                "submit",
            )["orders"][0]
            desk.command("operator", "prepare", dict(order_id=o["id"]), "prepare")
            desk.command("operator", "deliver", dict(order_id=o["id"]), "deliver")
            require(desk.reconcile()["status"] == "matched", "BENCHMARK_DIVERGENCE")

        end_to_end = distribution(lifecycle, 30)
        desk = Desk(Path(tmp) / "reads")
        reads = distribution(desk.snapshot, 100)
        loads = [concurrent_submissions(Path(tmp) / f"load-{n}", n) for n in (1, 4, 8)]
    policy = json.loads((HOME / "config/risk-v1.json").read_text())
    request = {
        "schema_version": 1,
        "now_ms": START_MS,
        "attempts": 0,
        "ledger": {
            "last_ms": START_MS,
            "policy": policy,
            "snapshot": {
                "accounts": {ACCOUNT: {"as_of_ms": START_MS, "positions": {}}},
                "quotes": {"ALFA": {"as_of_ms": START_MS, "mark_cents": 10002}},
            },
            "reservations": {},
            "switches": {"global": False, "accounts": []},
            "inconsistent": False,
        },
        "order": {
            "id": "bench",
            "account": ACCOUNT,
            "symbol": "ALFA",
            "side": "buy",
            "quantity": 5,
            "limit_cents": 10003,
        },
    }
    risk = distribution(
        lambda: worker(RISK, ["target/release/risk-snapshot"], stdin=request), 100
    )
    from .execution import route

    routing = distribution(
        lambda: route(
            dict(symbol="ALFA", side="buy", limit_cents=10003),
            dict(
                bid_cents=10001,
                ask_cents=10003,
                depth={"EAST": 40, "WEST": 40},
                sequence=1,
            ),
            10,
        ),
        50,
    )
    return dict(
        schema_version=1,
        platform=platform.platform(),
        architecture=platform.machine(),
        processor=platform.processor(),
        python=platform.python_version(),
        rust=subprocess.check_output(["rustc", "--version"], text=True).strip()
        if shutil.which("rustc")
        else "1.99.0 (image build pin)",
        book_fixture_bytes=(MONOREPO / ITCH / "fixtures/session.bin").stat().st_size,
        book_rounds=1000,
        book_warmup_rounds=10,
        itch=native,
        risk_process_including_serialization=risk,
        risk_in_process=json.loads(
            worker(RISK, ["target/release/risk-snapshot", "--benchmark"], stdin=request)
        ),
        concurrent_approved_parent_submissions=loads,
        hardware=subprocess.check_output(
            ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
        ).strip()
        if platform.system() == "Darwin"
        else platform.machine(),
        sqlite_read_snapshot=reads,
        routing_process=routing,
        single_parent_full_lifecycle=end_to_end,
        errors=0,
        limitations="Single worker, warm filesystem cache, 22 ITCH messages per pass. Lifecycle includes new databases, one share, review, risk, routing, posting and reconciliation. Subprocess performance includes startup. Reservation throughput includes Rust risk and C++ scheduling subprocesses and a durable SQLite commit. The load sweep uses one account and 16 submissions per run.",
    )
