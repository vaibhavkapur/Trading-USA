from datetime import datetime

import pytest

from trading.desk import Desk
from trading.domain import ProposalRequest
from trading.tools import Refusal


@pytest.fixture
def desk(tmp_path):
    return Desk(
        tmp_path / "desk.sqlite",
        clock=lambda: datetime.fromisoformat("2025-01-06T15:00:00Z"),
    )


def make(desk, text="Buy 2 shares of AAPL at 100.00", key="first"):
    return desk.propose(
        ProposalRequest(conversation="alice", request_id=key, text=text)
    )


def test_idempotent_and_bound(desk):
    result = make(desk)
    assert make(desk) == result
    assert (
        desk.approve("alice", result["proposal_hash"]).proposal_hash
        == result["proposal_hash"]
    )
    with pytest.raises(Refusal, match="request_id_conflict"):
        make(desk, "Sell 2 shares of AAPL at 100.00")
    with pytest.raises(Refusal, match="unknown_proposal"):
        desk.approve("bob", result["proposal_hash"])


@pytest.mark.parametrize(
    "order,reason",
    [
        ("Buy 51 shares of AAPL at 100", "share_limit"),
        ("Buy 30 shares of MSFT at 250", "order_notional"),
        ("Sell 6 shares of AAPL at 100", "insufficient_shares"),
    ],
)
def test_denials(desk, order, reason):
    result = make(desk, order)
    assert reason in result["risk"]["reasons"]
    with pytest.raises(Refusal, match=reason):
        desk.approve("alice", result["proposal_hash"])


def test_size_boundaries_are_monotone(desk):
    for qty in range(1, 62):
        result = make(desk, f"Buy {qty} shares of AAPL at 100", str(qty))
        assert result["risk"]["allowed"] == (qty <= 30)
        assert ("symbol_exposure" in result["risk"]["reasons"]) == (qty > 45)
        assert ("share_limit" in result["risk"]["reasons"]) == (qty > 50)
