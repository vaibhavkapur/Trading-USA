"""Independent checks on persisted experiment output and its underlying inputs."""

from dataclasses import asdict
from datetime import datetime, time, timezone
from hashlib import sha256
from zoneinfo import ZoneInfo

from .domain import ResearchError, RiskReview, digest
from .evidence import PINS, asset, replay_dataset, validate_citations
from .experiment import worker_source


def ratio_bps(numerator, denominator):
    return (10000 * numerator + denominator - 1) // denominator


def expected_window(ticket, sessions):
    result = []
    ny = ZoneInfo("America/New_York")
    for session in sessions:
        day = datetime.fromisoformat(session).date()
        timestamps = [
            datetime.combine(day, t, ny).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            for t in (time(9, 30), time(16))
        ]
        if ticket.as_of < timestamps[0] and timestamps[1] <= ticket.evaluate_through:
            result.append((session, *timestamps))
    return result


def risk_review(ticket, evidence, hypothesis, run):
    policy = asset("policy.json")
    dataset, bars = replay_dataset(ticket)
    window = expected_window(ticket, policy["sessions"])
    try:
        validate_citations(ticket, evidence, hypothesis)
        citations_ok = True
    except ResearchError:
        citations_ok = False
    spec = ticket.spec
    checks = {
        "citations": citations_ok,
        "temporal_order": all(v["available_at"] <= ticket.as_of for v in evidence.values())
        and all(ticket.as_of < b["open_at"] < b["close_at"] <= ticket.evaluate_through for b in bars),
        "data_quality": [(b["session"], b["open_at"], b["close_at"]) for b in bars] == window
        and all(type(b[k]) is int and b[k] > 0 for b in bars for k in ("open_cents", "close_cents")),
        "reproducible_inputs": run.dataset == asdict(dataset)
        and run.spec == asdict(spec)
        and run.engine == spec.template
        and run.engine_sha256 == sha256(worker_source()).hexdigest()
        and run.seed == 0
        and run.schema_version == 1
        and run.hypothesis_sha256 == digest(asdict(hypothesis)),
        "ledger": len(run.ledger) == len(bars),
        "costs": spec.fee_bps >= policy["min_fee_bps"],
    }
    cash = peak = spec.capital_cents
    position = concentration = drawdown = total_fees = 0
    budget = cash * spec.allocation_bps // 10000
    for i, (bar, row) in enumerate(zip(bars, run.ledger)):
        bought, sold = row["bought"], row["sold"]
        if not all(type(v) is int and v >= 0 for v in (bought, sold)):
            checks["ledger"] = False
            break
        entry, exit_price = bar["open_cents"], bar["close_cents"]
        buy_value, sale_value = bought * entry, sold * exit_price
        buy_fee, sell_fee = [(v * spec.fee_bps + 9999) // 10000 for v in (buy_value, sale_value)]
        if i == 0 and hypothesis.eligible:
            # Largest whole position affordable with the target budget and entry fee.
            next_value = (bought + 1) * entry
            checks["ledger"] &= (
                buy_value + buy_fee <= budget < next_value + (next_value * spec.fee_bps + 9999) // 10000
            )
        else:
            checks["ledger"] &= bought == 0
        cash -= buy_value + buy_fee
        position += bought
        checks["ledger"] &= sold == (position if i == len(bars) - 1 else 0)
        for mark in (entry, exit_price):
            value = cash + position * mark
            if value <= 0:
                checks["ledger"] = False
                break
            concentration = max(concentration, ratio_bps(position * mark, value))
            peak = max(peak, value)
            drawdown = max(drawdown, ratio_bps(peak - value, peak))
        cash += sale_value - sell_fee
        position -= sold
        equity = cash + position * exit_price
        drawdown = max(drawdown, ratio_bps(peak - equity, peak))
        total_fees += buy_fee + sell_fee
        checks["costs"] &= row["fees_cents"] == buy_fee + sell_fee
        checks["ledger"] &= (
            cash >= 0
            and position >= 0
            and row["session"] == bar["session"]
            and (row["shares"], row["cash_cents"], row["equity_cents"]) == (position, cash, equity)
        )
    checks["ledger"] &= position == 0 and run.net_pnl_cents == cash - spec.capital_cents
    checks.update(
        concentration=concentration <= policy["max_concentration_bps"],
        drawdown=drawdown <= policy["max_drawdown_bps"],
    )
    return RiskReview(
        "independent-risk-v1",
        checks,
        {
            "peak_concentration_bps": concentration,
            "max_drawdown_bps": drawdown,
            "total_fees_cents": total_fees,
            "policy": policy,
            "policy_sha256": PINS["policy.json"],
        },
    )


def evaluate(ticket, run):
    final = run.ledger[-1]
    realized = final["cash_cents"] - ticket.spec.capital_cents
    return RiskReview(
        "cash-benchmark-v1",
        {
            "closed_position": final["shares"] == 0,
            "positive_net_pnl": realized > 0,
            "reconciled_pnl": realized == run.net_pnl_cents,
        },
        {"net_pnl_cents": realized, "benchmark_pnl_cents": 0},
    )
