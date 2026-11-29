from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest

from multi_broker.config import CAPABILITIES
from multi_broker.domain import EngineError, OrderIntent
from multi_broker.engine import Engine


def order(symbol="DEMO", **changes):
    return OrderIntent(
        **(
            {
                "client_order_id": "one",
                "instrument": {"symbol": symbol},
                "quantity": 4,
                "side": "buy",
            }
            | changes
        )
    )


@pytest.fixture
def engine(tmp_path):
    engine = Engine(tmp_path)
    yield engine
    engine.close()


def test_recover_after_restart_without_duplicate(tmp_path):
    e = Engine(tmp_path)
    intent = order("LOST")
    assert e.submit(intent)["state"] == "uncertain"
    assert e.account("alpaca")["difference"].cash_difference_usd == -100
    e.close()
    e = Engine(tmp_path)
    try:
        assert e.drain() == []
        assert e.submit(intent)["state"] == "uncertain"
        assert e.reconcile("one")["state"] == "filled"
        assert len(e.reconcile("one")["fills"]) == 1
        assert e.account("alpaca")["difference"].cash_difference_usd == 0
        assert [event["kind"] for event in e.events()].count("dispatch_claimed") == 1
    finally:
        e.close()


def test_concurrent_idempotency(engine):
    with ThreadPoolExecutor(4) as pool:
        answers = list(pool.map(engine.submit, [order()] * 8))
    assert all(a == answers[0] for a in answers)
    assert len(answers[0]["fills"]) == 1
    with pytest.raises(EngineError, match="different intent"):
        engine.submit(order(quantity=5))


@pytest.mark.parametrize(
    "fields",
    [
        {"broker": "ibkr"},
        {"session": "extended"},
        {"quantity": 101},
        {"order_type": "limit", "limit_price": "7000"},
    ],
)
def test_rejected_before_dispatch(engine, fields):
    with pytest.raises(EngineError):
        engine.submit(order(**fields))
    assert engine.events() == []


def test_sell_and_cancel(engine):
    assert engine.submit(order("PART", side="sell"))["state"] == "partially_filled"
    assert engine.cancel("one")["state"] == "canceled"
    totals = engine.account("alpaca")
    assert totals["projected"].positions == {"PART": -2}
    assert totals["observed"].cash_usd == Decimal(100101)
    assert totals["difference"].position_differences == {}


def test_rate_budget_is_separate_and_expires(engine, monkeypatch):
    cfg = CAPABILITIES["alpaca"].model_copy(update={"calls_per_minute": 1})
    monkeypatch.setitem(CAPABILITIES, "alpaca", cfg)
    engine.clock = lambda: 100
    engine.submit(order())
    with pytest.raises(EngineError, match="budget"):
        engine.submit(order(client_order_id="two"))
    assert (
        engine.submit(order(client_order_id="other", broker="tradier"))["state"]
        == "filled"
    )
    engine.clock = lambda: 160
    assert engine.submit(order(client_order_id="two"))["state"] == "filled"


def test_crash_before_or_after_claim(engine, monkeypatch):
    dispatch = engine._dispatch

    def crash(*_):
        raise RuntimeError("crash")

    monkeypatch.setattr(engine, "_dispatch", crash)
    with pytest.raises(RuntimeError):
        engine.submit(order())
    monkeypatch.setattr(engine, "_dispatch", dispatch)
    monkeypatch.setattr(engine.adapters["alpaca"], "submit", crash)
    with pytest.raises(RuntimeError):
        engine.drain()
    assert engine.drain() == []
    assert engine.get("one")["state"] == "uncertain"
    with pytest.raises(EngineError, match="not found"):
        engine.reconcile("one")
    assert engine.events()[-1]["kind"] == "reconciliation_failed"


@pytest.mark.parametrize("side", ["buy", "sell"])
def test_cumulative_execution_sequences(engine, monkeypatch, side):
    """Check the ledger for many possible partitions of one order into fills."""
    import random

    from multi_broker.domain import Report

    rng = random.Random(42)
    for i in range(8):
        order_id = f"partition-{i}"
        qty = rng.randint(2, 30)
        intent = order("HOLD", client_order_id=order_id, quantity=qty, side=side)
        initial = Report.model_validate(engine.submit(intent)["last_report"])
        cumulative = 0
        value = Decimal(0)
        while cumulative < qty:
            n = rng.randint(1, qty - cumulative)
            cumulative += n
            value += n * Decimal(rng.randint(1000, 2000)) / 100
            report = initial.model_copy(
                update={
                    "state": "filled" if cumulative == qty else "partially_filled",
                    "filled_quantity": cumulative,
                    "filled_value": value,
                }
            )
            monkeypatch.setattr(
                engine.adapters["alpaca"], "status", lambda _, r=report: r
            )
            snapshot = engine.reconcile(order_id)
            assert engine.reconcile(order_id) == snapshot
            assert sum(f["quantity"] for f in snapshot["fills"]) == cumulative
            assert sum(Decimal(f["value_usd"]) for f in snapshot["fills"]) == value
        # Stale report must leave the fully filled projection intact.
        monkeypatch.setattr(engine.adapters["alpaca"], "status", lambda _, r=initial: r)
        with pytest.raises(EngineError, match="terminal"):
            engine.reconcile(order_id)
        assert engine.get(order_id) == snapshot
        engine.clock = lambda i=i: 2000000000 + i * 60
