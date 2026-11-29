from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest

from trading.desk import Desk
from trading.domain import ProposalRequest, ResearchRequest
from trading.tools import ACCOUNT, POSITIONS, Refusal


def order(desk, text="Buy 2 shares of AAPL at 100", id="one"):
    return desk.propose(ProposalRequest(conversation="c", request_id=id, text=text))[
        "proposal_hash"
    ]


def balances(desk):
    facts = desk.research(ResearchRequest(conversation="c", text="Research AAPL"))[
        "citations"
    ]
    by_tool = {e["tool"]: e["data"] for e in facts}
    return (by_tool[ACCOUNT]["cash"], by_tool[POSITIONS]["holdings"]["AAPL"])


def test_timeout_restart_and_reconcile(tmp_path):
    path = tmp_path / "desk.db"
    desk = Desk(path)
    key = order(desk)
    with pytest.raises(Refusal, match="approval_required"):
        desk.submit("c", key)
    desk.approve("c", key)
    assert desk.submit("c", key, lose_ack=True).status == "unknown"
    desk = Desk(path)
    assert desk.submit("c", key).status == "unknown"
    desk.switch(False)
    assert desk.reconcile("c", key).status == "filled"
    assert desk.submit("c", key).filled_qty == 2
    assert balances(desk) == ("9800.00", 7)


def test_concurrent_retries(tmp_path):
    desk = Desk(tmp_path / "desk.db")
    key = order(desk)
    desk.approve("c", key)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: desk.submit("c", key), range(12)))
    assert all(r == results[0] for r in results)
    assert balances(desk) == ("9800.00", 7)


def test_recheck_and_switch(tmp_path):
    desk = Desk(tmp_path / "desk.db")
    keys = [order(desk, "Sell 4 shares of AAPL at 99", k) for k in ("one", "two")]
    for key in keys:
        desk.approve("c", key)
    desk.switch(False)
    with pytest.raises(Refusal, match="execution_disabled"):
        Desk(desk.store.path).submit("c", keys[0])
    desk.switch(True)
    assert desk.submit("c", keys[0]).status == "filled"
    with pytest.raises(Refusal, match="insufficient_shares"):
        desk.submit("c", keys[1])


def test_price_and_expiry(tmp_path):
    desk = Desk(tmp_path / "desk.db")
    key = order(desk, "Buy 1 share of AAPL at 95")
    desk.approve("c", key)
    assert desk.submit("c", key).status == "cancelled"
    assert balances(desk) == ("10000.00", 5)
    key = order(desk, id="two")
    approval = desk.approve("c", key)
    desk.store.clock = lambda: approval.expiry + timedelta(microseconds=1)
    with pytest.raises(Refusal, match="approval_expired"):
        desk.submit("c", key)


def test_approval_cannot_be_transferred_between_orders(tmp_path):
    desk = Desk(tmp_path / "approvals.sqlite")
    one = order(desk, id="one")
    two = order(desk, id="two")
    approval = desk.approve("c", one)
    with desk.store.transaction() as db:
        db.execute(
            "UPDATE proposals SET approval=? WHERE hash=?",
            (approval.model_dump_json(), two),
        )
    with pytest.raises(Refusal, match="approval_mismatch"):
        desk.submit("c", two)
    assert balances(desk) == ("10000.00", 5)
