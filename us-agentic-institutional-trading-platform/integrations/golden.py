"""Check native domain values against project-owned golden fixtures."""

from decimal import Decimal
import json
from desk.common import MONOREPO, require


def compare(name, v):
    base = MONOREPO / name / "fixtures"

    def read(filename="expected.json"):
        return json.loads((base / filename).read_text())

    if name == "ai-financial-research-agent":
        expected = read("mrdn-expected.json")
        valid = v == expected
    elif name == "agentic-trading-platform":
        expected = json.loads(
            (MONOREPO / name / "src/trading/fixtures/expected-demo-v1.json").read_text()
        )
        valid = v == expected["research"]
    elif name == "multi-broker-trading-engine":
        valid = v == read("expected-demo.json")
    elif name in {
        "crypto-market-making-simulator",
        "institutional-order-management-system",
    }:
        valid = v == read()
    elif name == "options-strategy-engine":
        valid = (v["net_debit_cents"], v["unpaired_long"], v["max_loss_cents"]) == (
            44500,
            1,
            44500,
        )
    elif name == "statistical-arbitrage-platform":
        expected = read()
        valid = (
            v["selected_strategy"] == expected["selected_strategy"]
            and v["validation_net_cents"] == expected["validation_net_cents"]
        )
        valid = (
            valid
            and len(v["folds"]) == len(expected["folds"])
            and all(
                a["model"]["pair"] == b["pair"]
                and [t["metrics"] for t in a["trials"]] == b["trials"]
                for a, b in zip(v["folds"], expected["folds"])
            )
        )
    elif name == "ai-portfolio-manager":
        projection = v["proposal"]["projection"]
        golden = read()["minimum_variance"]
        valid = (
            projection["total_fees"] == golden["fees"]
            and projection["snapshot"]["positions"] == golden["positions"]
        )
    elif name == "quantitative-backtesting-platform":
        expected = read("expected-metrics.json")["strategies"]
        valid = {r["strategy"] for r in v["comparison"]} == set(expected) and all(
            expected[r["strategy"]]["net_return"] == r["net_return"]
            for r in v["comparison"]
        )
    elif name == "transaction-cost-analysis-engine":
        expected = read()

        def amt(value):
            return None if value is None else Decimal(value)

        valid = {
            r["order_id"]: [amt(r[c]) for c in expected["columns"]] for r in v["orders"]
        } == {k: [amt(x) for x in row] for k, row in expected["orders"].items()}
    elif name == "prediction-market-analytics":
        expected = read()
        valid = all(
            expected[k] == v["evaluation"][k]
            for k in ("scored", "contracts", "determinate", "brier_score")
        )
    elif name == "earnings-analysis-agent":
        valid = [r["event"]["id"] for r in v["events"]] == [
            r["release"] for r in read("replay/expected.json")
        ]
    elif name == "execution-management-system":
        golden = read("expected_report.json")
        valid = [
            {k: x for k, x in r.items() if k != "events"} for r in v["results"]
        ] == golden["results"]
    elif name == "etf-arbitrage-simulator":
        valid = v["summary"] == read()["summary"]
    elif name == "market-microstructure-analytics":
        valid = all(v[k] == n for k, n in read()["counts"].items())
    elif name == "ai-hedge-fund-research-platform":
        expected = read("expected_demo.json")
        valid = all(
            r["status"] == expected[r["ticket"]]["status"]
            and r["net_pnl_cents"] == expected[r["ticket"]]["net_pnl_cents"]
            for r in v["experiments"]
        )
    else:
        # ITCH, FIX recovery, SOR and risk validate their native transcripts in execute().
        valid = name in {
            "nasdaq-order-book-reconstruction",
            "fix-protocol-trading-gateway",
            "smart-order-routing-engine",
            "pre-trade-risk-engine",
        }
    require(valid, "ADAPTER_GOLDEN_MISMATCH")
