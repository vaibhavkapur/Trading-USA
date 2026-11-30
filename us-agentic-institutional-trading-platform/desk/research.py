import hashlib
import json
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from .adapters import execute, PAIRS
from .common import HOME, MONOREPO, digest, require, worker, write_json
from .store import event, get

PROMPT = "Find a candidate US equity pair in the provided historical fixture, evaluate a statistical-arbitrage hypothesis, propose a risk-constrained simulated allocation and show execution costs."
SHORT_PROMPT = "Evaluate the fixture equity pair and propose a simulated allocation."


def finish(desk, ticket_id):
    with desk.tx(False) as db:
        t = get(db, "ticket", ticket_id)
    if t["status"] != "queued":
        return t
    try:
        run = experiment(t, desk.directory)
    except (ValueError, OSError, KeyError) as error:
        with desk.tx() as db:
            t = get(db, "ticket", ticket_id)
            if t["status"] == "queued":
                t.update(status="failed", error=str(error))
                event(
                    db,
                    "ticket",
                    ticket_id,
                    t,
                    "research.failed",
                    "research-worker",
                    ticket_id,
                    t["now_ms"],
                )
        return t
    with desk.tx() as db:
        t = get(db, "ticket", ticket_id)
        if t["status"] == "queued":
            event(
                db,
                "run",
                run["id"],
                run,
                "experiment.completed",
                "research-worker",
                ticket_id,
                t["now_ms"],
            )
            t.update(status="completed", run_id=run["id"])
            event(
                db,
                "ticket",
                ticket_id,
                t,
                "research.completed",
                "research-worker",
                ticket_id,
                t["now_ms"],
            )
    return t


def experiment(ticket, directory):
    with TemporaryDirectory() as tmp:
        out = Path(tmp)
        report = execute(PAIRS, out)
        filing = execute("ai-financial-research-agent", out)
        earnings = execute("earnings-analysis-agent", out)
        require(
            all(
                datetime.fromisoformat(
                    r["event"]["filed_at"].replace("Z", "+00:00")
                ).timestamp()
                * 1000
                <= ticket["now_ms"]
                for r in earnings["events"]
            ),
            "FUTURE_INFORMATION",
        )
    require(
        report["schema_version"] == 1 and report["folds"][-1]["role"] == "holdout",
        "INVALID_EXPERIMENT",
    )
    h = report["folds"][-1]
    m = h["model"]
    require(
        m is not None and m["formed_at"] < h["evaluation"][0], "NO_POINT_IN_TIME_MODEL"
    )
    require(
        datetime.fromisoformat(h["evaluation"][1].replace("Z", "+00:00")).timestamp()
        * 1000
        <= ticket["now_ms"],
        "FUTURE_INFORMATION",
    )
    for claims in filing["sections"].values():
        for claim in claims:
            require(
                claim["evidence_ids"]
                and all(i in filing["evidence"] for i in claim["evidence_ids"]),
                "MISSING_EVIDENCE",
            )
    trial = next(
        t
        for t in h["trials"]
        if t["run"]["strategy"] == report["selected_strategy"]
        and t["run"]["cost_multiplier"] == 1
    )
    allocation = json.loads(
        worker(
            "ai-portfolio-manager",
            [".venv/bin/python", HOME / "scripts/allocation.py"],
            stdin=dict(
                pair=m["pair"],
                account=ticket["account"],
                quotes=ticket["quotes"],
                now_ms=ticket["now_ms"],
            ),
        )
    )
    source = MONOREPO / PAIRS
    code_hash = digest(
        {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted((source / "src/statarb").glob("*.py"))
        }
    )
    report_hash = digest(report)
    manifest = dict(
        strategy=report["experiment_version"],
        dataset=report["provenance"],
        parameters=report["configuration"],
        split=[
            dict(role=f["role"], formation=f["formation"], evaluation=f["evaluation"])
            for f in report["folds"]
        ],
        code_hash=code_hash,
        seed=report["provenance"]["seed"],
        output_hash=report_hash,
        fees_bps=report["configuration"]["fee_bps"],
        variants=len(report["validation_net_cents"]),
    )
    write_json(directory / "artifacts" / (report_hash + ".json"), report)
    run = dict(
        schema_version=1,
        manifest=manifest,
        pair=m["pair"],
        strategy=report["selected_strategy"],
        holdout=trial["metrics"],
        validation=report["validation_net_cents"],
        equity=[
            {"date": d["close"][:10], "cents": d["equity_cents"]}
            for d in trial["run"]["days"]
        ],
        allocation=allocation,
        orders=allocation["orders"],
        filing=filing,
        earnings=[
            dict(event=r["event"], observations=r["observations"][:1])
            for r in earnings["events"]
        ],
        trace=[
            {"role": r, "tool": tool, "reference": ref}
            for r, tool, ref in [
                ("Supervisor", "match_fixture_request", digest(ticket["prompt"])),
                ("Financial research", "validate_filing", digest(filing["evidence"])),
                (
                    "Earnings intelligence",
                    "extract_dated_observations",
                    digest(earnings["events"]),
                ),
                ("Quantitative research", "walk_forward_pairs", report_hash),
                ("Portfolio", "size_long_only_targets", digest(allocation)),
                ("Execution planning", "plan_twap", digest(allocation["orders"])),
            ]
        ],
        limitations="One synthetic pair fixture. The holdout includes simulated shorts. The separate execution exercise targets 4% per name, long-only. The filing illustrates citation handling for a different issuer.",
    )
    return dict(run, id=digest(run))
