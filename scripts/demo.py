"""Compare policies from identical snapshots using the release-mode offline engine."""
import argparse
import hashlib
import json
import os
from decimal import Decimal
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
POLICIES = ("price", "cost", "single:ALPHA")


def build():
    subprocess.run(["cargo", "build", "--quiet", "--release", "--locked", "--offline"],
                   cwd=ROOT, check=True)
    metadata = subprocess.check_output(["cargo", "metadata", "--no-deps", "--offline",
                                        "--format-version=1"], cwd=ROOT)
    target = Path(json.loads(metadata)["target_directory"])
    return target / "release" / ("sor.exe" if os.name == "nt" else "sor")


def replay(binary, config, tape, policy):
    output = subprocess.check_output([str(binary), str(config), str(tape), policy], text=True)
    return [json.loads(line) for line in output.splitlines()]


def compare(binary, tapes):
    for tape in tapes:
        digest = hashlib.sha256(tape.read_bytes()).hexdigest()[:12]
        print(f"{tape.name}  sha256 {digest}")
        for policy in POLICIES:
            rows = replay(binary, ROOT / "config/venues.sor", tape, policy)
            m = rows[-1]
            rate = 100 * Decimal(m["filled"]) / m["requested"]
            cost = m["effective_cost_x2"]
            cents = (f'{Decimal(cost) / (200 * m["filled"]):.3f} cents/share'
                     if cost is not None and m["filled"] else "unavailable")
            fills = {}
            for row in rows:
                if row["event"] == "fill":
                    name = row["venue"]
                    fills[name] = fills.get(name, 0) + row["quantity"]
            routes = ", ".join(f"{v} {qty}" for v, qty in sorted(fills.items()))
            failures = [f'{r["venue"]} {r["reason"]}' for r in rows if r["event"] == "reject"]
            print(f'  {policy:<12} {m["filled"]:>4}/{m["requested"]}  {rate:>5.1f}%  '
                  f'{cents:>17}  {routes or "no fills"}')
            if failures:
                print(" " * 15 + "rejections: " + ", ".join(failures))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tapes", type=Path, nargs="*")
    args = parser.parse_args()
    compare(build(), args.tapes or [ROOT / "fixtures/demo.sor", ROOT / "fixtures/outage.sor"])
