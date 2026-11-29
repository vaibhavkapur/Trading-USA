#!/usr/bin/env python3
"""Drive separate OMS processes so recovery uses only durable state."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def fixture(name):
    return json.loads((ROOT / "fixtures" / name).read_text())


def check(actual, expected, step):
    if actual != expected:
        raise RuntimeError(f"{step}: expected {expected!r}, got {actual!r}")


def demo(binary, directory):
    path = directory / "demo.sqlite"

    def run(*args, body=None, exit_code=0):
        result = subprocess.run(
            [str(binary), str(path), *args], text=True, capture_output=True,
            input=json.dumps(body) if body is not None else None, timeout=30,
        )
        if result.returncode != exit_code:
            raise RuntimeError(f"{args}: exit {result.returncode}, {result.stderr}")
        if exit_code == 75:
            print(result.stderr.strip(), file=sys.stderr)
        return json.loads(result.stdout) if result.stdout.strip() else None

    submit, fill, cancel = fixture("commands.json")
    run("command", body=submit)
    run("worker")
    check(run("snapshot"), 2, "snapshot cutoff")

    run("command", body=fill)
    run("worker", "--crash-after-apply", exit_code=75)
    check(run("metrics")["pending_deliveries"], 1, "unacknowledged fill")
    before_restart = run("state")
    run("worker")
    check(run("state"), before_restart, "fill redelivery")
    check(run("replay"), before_restart, "replay after restart")

    run("command", body=cancel)
    run("worker", "--crash-after-publish", exit_code=75)
    run("worker")
    live = run("state")
    check(run("replay"), live, "journal replay")
    for flags in [[], ["--full"]]:
        run("rebuild", *flags)
        check(run("state"), live, "projection rebuild")

    metrics = run("metrics")
    order = live["orders"]["DEMO-1"]
    position = live["positions"]["XYZ"]
    summary = {
        "order_id": "DEMO-1", "status": order["status"], "version": order["version"],
        "filled_shares": order["filled"], "canceled_shares": order["canceled"],
        "position_shares": position["shares"], "cash_cents": position["cash_cents"],
        "fees_cents": position["fees_cents"], "stream_records": metrics["stream_records"],
        "applied_events": metrics["applied_events"],
        "reconciliation_breaks": run("reconcile", body=fixture("statement.json")),
    }
    check(summary, fixture("expected.json"), "offline acceptance")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", required=True, type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="oms-demo-") as tmp:
        demo(args.binary.resolve(), Path(tmp))
