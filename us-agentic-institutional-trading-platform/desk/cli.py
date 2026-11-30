import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
from .adapters import REGISTRY, verify
from .common import STATE, DeskError, require, write_json
from .demo import run
from .service import Desk
from .validation import independent_checks


def run_demo():
    result = run(STATE / "demo")
    desk = Desk(STATE / "demo")
    result["independent_checks"] = independent_checks(desk)
    write_json(STATE / "demo-summary.json", result)
    write_json(STATE / "demo-trace.json", desk.audit())
    return result


def backup(source, target):
    require(not target.exists(), "DESTINATION_EXISTS")
    target.mkdir(parents=True)
    try:
        # All application-initiated writes to either database take the OMS lock first.
        with source.tx():
            for path in (source.path, source.venue_path):
                with (
                    closing(sqlite3.connect(path)) as db,
                    closing(sqlite3.connect(target / path.name)) as dest,
                ):
                    db.backup(dest)
            if (source.directory / "artifacts").exists():
                shutil.copytree(source.directory / "artifacts", target / "artifacts")
        restored = Desk(target)
        return restored.reconcile()
    except BaseException:
        shutil.rmtree(target)
        raise


def main():
    p = argparse.ArgumentParser(description="Northline offline simulation desk")
    sub = p.add_subparsers(dest="task", required=True)
    for action in (
        "demo",
        "demo-reset",
        "demo-resilience",
        "demo-replay",
        "demo-assets",
        "seed",
        "access",
        "report",
        "doctor",
        "paper-status",
        "benchmark",
    ):
        sub.add_parser(action)
    check = sub.add_parser("verify")
    check.add_argument("components", nargs="*")
    sv = sub.add_parser("serve")
    sv.add_argument("--host", choices=["127.0.0.1", "0.0.0.0"], default="127.0.0.1")
    sv.add_argument("--port", type=int, default=int(os.getenv("DESK_PORT", "8765")))
    bk = sub.add_parser("backup")
    bk.add_argument("destination", type=Path)
    a = p.parse_args()
    require(os.getenv("TRADING_MODE", "simulation") == "simulation", "MODE_MISMATCH")
    if a.task == "demo":
        data = run_demo()
    elif a.task in ("demo-resilience", "demo-replay", "demo-assets"):
        from .scenarios import assets_demo, replay_demo, resilience_demo

        data = {
            "demo-resilience": resilience_demo,
            "demo-replay": replay_demo,
            "demo-assets": assets_demo,
        }[a.task](STATE)
        write_json(STATE / (a.task + ".json"), data)
    elif a.task == "demo-reset":
        # Solely the dedicated scripted account is reset.
        if (STATE / "demo").exists():
            shutil.rmtree(STATE / "demo")
        data = run_demo()
    elif a.task == "verify":
        names = a.components or list(REGISTRY)
        require(all(n in REGISTRY for n in names), "UNKNOWN_COMPONENT")
        result = verify(names, STATE)
        return int(any(r["status"] != "verified" for r in result))
    elif a.task == "serve":
        import uvicorn
        from .api import create_app

        uvicorn.run(create_app(), host=a.host, port=a.port, access_log=False)
        return 0
    elif a.task == "seed":
        desk = Desk(STATE / "session")
        data = dict(account=desk.snapshot()["account"], state=str(STATE))
    elif a.task == "access":
        from .api import credentials

        data = credentials(STATE)
    elif a.task == "paper-status":
        data = dict(
            mode="simulation",
            external_submission=False,
            provider="Alpaca",
            reason="A separately verified eligible paper account is required. The flagship exposes offline execution only.",
            fixture_workflow="python -m desk.cli verify multi-broker-trading-engine",
        )
    elif a.task == "backup":
        data = backup(Desk(STATE / "session"), a.destination)
    elif a.task == "benchmark":
        from .performance import benchmark

        data = benchmark()
        write_json(STATE / "benchmark.json", data)
    elif a.task == "report":

        def load(name):
            f = STATE / name
            return json.loads(f.read_text()) if f.exists() else None

        data = {
            "components": [
                load("checks/" + name + ".json")
                or {"component": name, "status": "unverified"}
                for name in REGISTRY
            ],
            "demo": load("demo-summary.json"),
            "benchmark": load("benchmark.json"),
        }
        write_json(STATE / "report.json", data)
    else:
        data = {
            "python": sys.version.split()[0],
            "executables": {
                k: shutil.which(k)
                for k in ("uv", "cargo", "rustc", "cmake", "c++", "docker")
            },
            "registry_components": len(REGISTRY),
            "state": str(STATE),
        }
    print(json.dumps(data, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (DeskError, OSError, sqlite3.Error) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
