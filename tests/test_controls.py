import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from unittest.mock import patch

import pytest

from portfolio_manager.desk import Approval, PaperDesk
from portfolio_manager.domain import D, Rejected
from portfolio_manager.explanation import facts, ranked_explanation

AT = "2025-03-28T17:00:00+00:00"


@pytest.fixture
def desk(case, tmp_path):
    return PaperDesk(tmp_path / "paper.sqlite", *case)


def issue(desk):
    _, p = desk.propose("minimum_variance", AT)
    return p, Approval(p.proposal_hash, "fixture-reviewer", AT)


def test_atomic_retry(desk):
    _p, a = issue(desk)
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: desk.execute(a, lambda: AT), range(2)))
    assert results[0] == results[1]
    assert results[0]["drift_after"]["triggered"] is False
    assert [r["event"] for r in desk.trace()] == [
        "proposal_created",
        "human_approved",
        "risk_gate_passed",
        "paper_filled",
        "drift_measured",
    ]
    _, new = desk.propose("minimum_variance", AT)
    assert not new.orders


def test_expired_and_wrong_hash(desk):
    p, a = issue(desk)
    for approval, clock, msg in [
        (a, p.expires_at, "expired"),
        (replace(a, proposal_hash="abc"), AT, "unknown proposal"),
        (replace(a, reviewer=" "), AT, "reviewer"),
    ]:
        with pytest.raises(Rejected, match=msg):
            desk.execute(approval, lambda clock=clock: clock)
    assert [e["event"] for e in desk.trace()].count("execution_rejected") == 3


def test_failed_gate_rolls_back(desk):
    _p, a = issue(desk)
    desk.policy = replace(desk.policy, max_turnover=D("0.1"))
    with pytest.raises(Rejected, match="changed"):
        desk.execute(a, lambda: AT)
    with desk.transaction() as db:
        assert desk.account(db) == desk.market.snapshot


def test_other_fill_invalidates_approval(desk):
    _, other = desk.propose("equal_weight", AT)
    _, a = issue(desk)
    desk.execute(a, lambda: AT)
    with pytest.raises(Rejected, match="changed"):
        desk.execute(Approval(other.proposal_hash, "tester", AT), lambda: AT)


def test_edit_is_rejected(desk):
    _p, a = issue(desk)
    with desk.transaction() as db:
        db.execute(
            "UPDATE proposals SET body=replace(body,'minimum_variance','risk_budget')"
        )
    with pytest.raises(Rejected, match="integrity"):
        desk.execute(a, lambda: AT)


def test_model_only_ranks_grounded_claims(desk):
    p, _ = issue(desk)
    evidence = facts(p)
    with patch("portfolio_manager.explanation.HTTPConnection") as conn:
        response = conn.return_value.getresponse.return_value
        response.status = 200
        for ids in [list(reversed(evidence)), ["invented"]]:
            response.read.return_value = json.dumps(
                {"message": {"content": json.dumps({"order": ids})}}
            ).encode()
            if ids == ["invented"]:
                with pytest.raises(Rejected, match="unsupported"):
                    ranked_explanation(p, "test")
            else:
                assert ranked_explanation(p, "test")["sentences"] == [
                    evidence[k] for k in ids
                ]
        assert f"{p.target.annual_volatility:.2%}" in evidence["risk"]
        assert f"{p.projection.total_fees:,.2f}" in evidence["cost"]


def test_mid_fill_storage_error_rolls_back_and_retries(desk):
    import sqlite3

    _, approval = issue(desk)
    with desk.transaction() as db:
        db.execute(
            "CREATE TRIGGER fail_receipt BEFORE UPDATE OF receipt ON proposals BEGIN SELECT RAISE(ABORT,'storage fault'); END"
        )
    with pytest.raises(sqlite3.DatabaseError, match="storage fault"):
        desk.execute(approval, lambda: AT)
    assert [e["event"] for e in desk.trace()] == ["proposal_created"]
    with desk.transaction() as db:
        assert desk.account(db) == desk.market.snapshot
        db.execute("DROP TRIGGER fail_receipt")
    assert desk.execute(approval, lambda: AT)["status"] == "filled"
