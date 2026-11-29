import pytest
from pydantic import ValidationError

from multi_broker.config import CAPABILITIES
from multi_broker.domain import OrderIntent


def intent(**changes):
    return OrderIntent(
        **(
            {
                "client_order_id": "first",
                "instrument": {"symbol": "DEMO"},
                "quantity": 4,
                "side": "buy",
            }
            | changes
        )
    )


@pytest.mark.parametrize(
    "fields",
    [
        {"quantity": 0},
        {"quantity": 1.2},
        {"quantity": True},
        {"limit_price": "3"},
        {"order_type": "limit"},
        {"client_order_id": "?bad"},
        {"side": "short"},
        {"schema_version": 2},
    ],
)
def test_invalid(fields):
    with pytest.raises(ValidationError):
        intent(**fields)


def test_session_matrix():
    assert not CAPABILITIES["alpaca"].supports(intent(session="extended"))
    extended = intent(session="extended", order_type="limit", limit_price="24.00")
    assert CAPABILITIES["ibkr"].supports(extended)
    assert not CAPABILITIES["tradier"].supports(extended)
