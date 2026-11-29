"""Whole offline workflow, including core subprocesses, excluding compilation and file export."""

import json
import os
import platform
import subprocess
import sys
from statistics import median
from time import perf_counter

from mm.replay import DEFAULTS, FIXTURES, ROOT, evaluate, settings


def main():
    cfg = settings(DEFAULTS)
    core = ROOT / "target" / "release" / "mm-replay"

    def replay():
        evaluate(FIXTURES, cfg, core, ["fixed", "skew"], ["conservative", "optimistic"])

    replay()
    samples = []
    for _ in range(25):
        start = perf_counter()
        replay()
        samples.append((perf_counter() - start) * 1000)
    print(
        json.dumps(
            dict(
                simulated=True,
                runs=25,
                policies=2,
                queues=2,
                tape_frames=sum(len(p.read_text().splitlines()) - 1 for p in FIXTURES),
                median_ms=round(median(samples), 3),
                min_ms=round(min(samples), 3),
                platform=platform.platform(),
                machine=platform.machine(),
                logical_cpus=os.cpu_count(),
                python=sys.version.split()[0],
                rustc=subprocess.check_output(["rustc", "-V"], text=True).strip(),
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
