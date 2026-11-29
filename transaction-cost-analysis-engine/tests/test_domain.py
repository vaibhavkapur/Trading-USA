from decimal import Decimal

import pytest

from tca.domain import DataError, Side, amount, timestamp


def test_units_and_clock():
    assert amount("-0.000001", signed=True) == Decimal("-0.000001")
    assert Side.BUY.sign == -Side.SELL.sign == 1
    assert timestamp("2025-01-06T09:30:00-05:00") == timestamp("2025-01-06T14:30:00Z")
    with pytest.raises(DataError):
        timestamp("2025-01-06T14:30:00")


@pytest.mark.parametrize("value", ["0", "-1", "NaN", "1e3", ".2", "0.0000001"])
def test_reject_invalid_amount(value):
    with pytest.raises(DataError):
        amount(value)
