"""Bounded offline calls. Preserve native output and require its declared v1 shape."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from .common import HOME, MONOREPO, DeskError, digest, require, worker, write_json

REGISTRY = {
    row["component"]: row
    for row in json.loads((HOME / "integrations/registry.yaml").read_text())
}
PAIRS = "statistical-arbitrage-platform"
ITCH = "nasdaq-order-book-reconstruction"
RISK = "pre-trade-risk-engine"
SOR = "smart-order-routing-engine"
FIX = "fix-protocol-trading-gateway"


def execute(name, out):
    spec = REGISTRY[name]
    out.mkdir(parents=True, exist_ok=True)
    args = [s.replace("{out}", str(out.resolve())) for s in spec["entrypoint"]]
    raw = worker(
        name,
        args,
        src=name
        in {"crypto-market-making-simulator", "quantitative-backtesting-platform"},
    )
    if name == PAIRS:
        value = json.loads((out / "experiment.json").read_text())
    elif name == ITCH:
        require(
            raw == (MONOREPO / name / "fixtures/expected.tsv").read_text(),
            "BOOK_MISMATCH",
        )
        rows = [line.split("\t") for line in raw.splitlines()]
        value = {"checkpoint": rows[-1], "updates": [r for r in rows if r[0] == "top"]}
    elif name == RISK:
        require(
            raw == (MONOREPO / name / "fixtures/expected.txt").read_text(),
            "RISK_REPLAY_MISMATCH",
        )
        value = {"decisions": raw.splitlines()}
    elif name == SOR:
        events = [json.loads(line) for line in raw.splitlines()]
        value = {
            "metrics": events[-1],
            "routes": [r for r in events if r["event"] == "decision"],
        }
        golden = json.loads((MONOREPO / name / "fixtures/expected.json").read_text())[
            "demo"
        ]["cost"]
        require(value["metrics"] == golden["metrics"], "ROUTING_MISMATCH")
    elif name == FIX:
        require("2 duplicates, 1 rejection" in raw, "FIX_RECOVERY_FAILED")
        value = {"transcript": raw.splitlines()}
    else:
        value = json.loads(raw)
    require(
        isinstance(value, dict) and spec["required_output"] in value,
        "CONTRACT_MISMATCH",
    )
    return value


def verify(names, state):
    results = []
    for name in names:
        try:
            with TemporaryDirectory() as tmp:
                value = execute(name, Path(tmp))
                # Paths in CLI summaries refer to ephemeral runs. Keep the actual report.
                if name == "etf-arbitrage-simulator":
                    value = json.loads(
                        (Path(value["directory"]) / "report.json").read_text()
                    )
                if name == "transaction-cost-analysis-engine":
                    value = json.loads((Path(tmp) / "tca" / "report.json").read_text())
                if name == "market-microstructure-analytics":
                    value.update(
                        json.loads(
                            (Path(tmp) / "features" / "lineage.json").read_text()
                        )
                    )
                for key in ("directory", "dashboard", "output", "manifest"):
                    value.pop(key, None)
                if name == "ai-hedge-fund-research-platform":
                    for row in value["experiments"]:
                        row["audit_hash"] = digest(
                            json.loads(Path(row.pop("audit")).read_text())
                        )
                from integrations.golden import compare

                compare(name, value)
                write_json(state / "components" / (name + ".json"), value)
                result = dict(
                    component=name,
                    status="verified",
                    output_hash=digest(value),
                    interface_version=1,
                )
        except (DeskError, OSError, ValueError, KeyError) as exc:
            result = dict(
                component=name, status="failed", error=str(exc), interface_version=1
            )
        write_json(state / "checks" / (name + ".json"), result)
        results.append(result)
        print(name, result["status"], result.get("error", ""), flush=True)
    return results
