import re
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum


class DataError(ValueError):
    """An input violates the replay contract."""


def timestamp(value: str) -> datetime:
    if not re.fullmatch(
        r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)", value
    ):
        raise DataError("expected offset-aware ISO timestamp with at most microsecond precision")
    return datetime.fromisoformat(value).astimezone(UTC)


def amount(value: str, *, signed: bool = False) -> Decimal:
    if not re.fullmatch(r"-?\d{1,9}(?:\.\d{1,6})?", value):
        raise DataError("expected fixed-point amount with up to 9 integer and 6 fractional digits")
    result = Decimal(value)
    if not signed and result <= 0:
        raise DataError("quantity and price must be positive")
    return result


class Side(StrEnum):
    BUY = "BUY"
    SELL = "SELL"

    @property
    def sign(self) -> int:
        return 1 if self == Side.BUY else -1


@dataclass(frozen=True)
class ParentOrder:
    order_id: str
    strategy: str
    symbol: str
    side: Side
    quantity: Decimal
    currency: str
    arrival: datetime
    horizon: datetime


@dataclass(frozen=True)
class ChildFill:
    fill_id: str
    order_id: str
    venue: str
    ts: datetime
    quantity: Decimal
    price: Decimal
    fee: Decimal


@dataclass(frozen=True)
class Quote:
    symbol: str
    ts: datetime
    bid: Decimal
    ask: Decimal


@dataclass(frozen=True)
class Trade:
    symbol: str
    ts: datetime
    quantity: Decimal
    price: Decimal
