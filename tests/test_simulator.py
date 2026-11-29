from decimal import Decimal

import pytest

from multi_broker.domain import BrokerUnavailable, OrderIntent
from multi_broker.simulator import FixtureBroker


@pytest.fixture(params=["alpaca", "tradier", "ibkr"])
def broker(request, tmp_path):
    return FixtureBroker(request.param, tmp_path / "broker.sqlite")


def order(symbol):
    return OrderIntent(
        client_order_id=symbol,
        instrument={"symbol": symbol},
        side="buy",
        order_type="limit",
        limit_price="110",
        quantity=4,
    )


def test_partial_then_cancel(broker):
    report = broker.submit(order("PART"))
    assert (report.state, report.filled_quantity) == ("partially_filled", 2)
    assert broker.cancel(order("PART"), report).state == "canceled"
    assert broker.status(order("PART")).filled_value == Decimal("101.00")
    assert broker.positions().cash_usd == Decimal(99899)
    assert broker.positions().positions == {"PART": 2}


def test_disconnect_and_reject(broker):
    with pytest.raises(BrokerUnavailable):
        broker.submit(order("LOST"))
    assert broker.status(order("LOST")).state == "filled"
    assert broker.submit(order("DENY")).state == "rejected"
    assert broker.positions().positions == {"LOST": 4}


def test_limit_price(broker):
    cheap = order("DEMO").model_copy(update={"limit_price": Decimal("1.00")})
    assert broker.submit(cheap).state == "open"
