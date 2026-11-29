"""Measure predetermined top-one answers and full offline brief latency."""

import argparse
from collections import Counter
import json
import platform
from pathlib import Path
from statistics import median
from time import perf_counter

from filing_research.report import generate
from filing_research.service import build_index, SAMPLES

ROOT = Path(__file__).resolve().parents[1]


def correct(case):
    index = build_index(case["company"], case["as_of"])
    if case["kind"] == "passage":
        matches = index.search(case["question"], limit=1)
        if case["expected"] is None:
            return not matches
        return bool(
            matches
            and (matches[0].text, matches[0].section)
            == (case["expected"], case["section"])
        )
    report = generate(index, case["unit"])
    claims = report["sections"]["financial_trends"]
    if case["expected"] is None:
        return not claims
    return bool(
        claims
        and case["expected"] in claims[0]["text"]
        and [report["evidence"][k]["value"] for k in claims[0]["evidence_ids"]]
        == case["values"]
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--runs", type=int, default=100)
    args = cli.parse_args()
    if args.runs < 1:
        cli.error("runs must be positive")
    cases = json.loads((ROOT / "fixtures/questions.json").read_bytes())
    failed = [c["question"] for c in cases if not correct(c)]
    elapsed = []
    for _ in range(args.runs):
        start = perf_counter()
        result = generate(build_index("MRDN", SAMPLES["MRDN"][1]))
        json.dumps(result)
        elapsed.append((perf_counter() - start) * 1000)
    print(
        json.dumps(
            dict(
                correct=len(cases) - len(failed),
                total=len(cases),
                failed=failed,
                groups=dict(Counter(c["kind"] for c in cases)),
                runs=args.runs,
                median_ms=round(median(elapsed), 3),
                python=platform.python_version(),
                machine=platform.machine(),
                platform=platform.system(),
            ),
            indent=2,
        )
    )
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
