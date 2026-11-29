"""V1 contracts. Monetary values travel as decimal strings, instants as UTC."""

import calendar
import re
from dataclasses import dataclass, fields, is_dataclass
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Optional, Tuple

VERSION = 1


class DataError(ValueError):
    """Input is malformed or ambiguous and cannot support a report."""


def utc(text: str) -> datetime:
    try:
        value = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if value.utcoffset() is None:
            raise ValueError()
        return value.astimezone(timezone.utc)
    except (ValueError, AttributeError, OverflowError) as exc:
        raise DataError(f"expected a timestamp with an offset, got {text!r}") from exc


def number(text: str) -> Decimal:
    if not isinstance(text, str) or not re.fullmatch(
        r"-?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?|\((?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?\)", text
    ):
        raise DataError(f"invalid decimal: {text!r}")
    try:
        return Decimal(text.replace(",", "").replace("(", "-").replace(")", ""))
    except InvalidOperation as exc:
        raise DataError(f"invalid decimal: {text!r}") from exc


@dataclass(frozen=True, order=True)
class Quarter:
    year: int
    quarter: int

    @classmethod
    def ending(cls, day: date, end_month: int):
        offset = (day.month - end_month - 1) % 12
        if offset % 3 != 2 or day.day != calendar.monthrange(day.year, day.month)[1]:
            raise DataError(f"{day} is not a fiscal quarter end")
        return cls(day.year + int(day.month > end_month), offset // 3 + 1)

    def back(self, count: int):
        year, q = divmod(self.year * 4 + self.quarter - 1 - count, 4)
        return Quarter(year, q + 1)

    def __str__(self):
        return f"FY{self.year} Q{self.quarter}"


@dataclass(frozen=True)
class EarningsEvent:
    id: str
    form: str
    filed_at: datetime
    period: Quarter
    file: str
    amends: Optional[str]


@dataclass(frozen=True)
class Citation:
    filing: str
    file: str
    anchor: str
    context: str
    quote: str
    filed_at: datetime


@dataclass(frozen=True)
class MetricObservation:
    metric: str
    value: Decimal
    unit: str
    period: Quarter
    basis: str
    duration: str
    share_index: Decimal
    sources: Tuple[Citation, ...]


@dataclass(frozen=True)
class GuidanceStatement:
    metric: str
    target: str
    basis: str
    low: Decimal
    high: Decimal
    source: Citation


@dataclass(frozen=True)
class Claim:
    direction: str
    source: Citation


@dataclass(frozen=True)
class Disclosure:
    event: EarningsEvent
    facts: Tuple[MetricObservation, ...]
    guidance: Tuple[GuidanceStatement, ...]
    claims: Tuple[Claim, ...]


@dataclass(frozen=True)
class Comparison:
    metric: str
    basis: str
    window: str
    unit: str
    previous: Optional[Decimal]
    current: Optional[Decimal]
    delta: Optional[Decimal]
    percent: Optional[Decimal]
    reason: Optional[str]
    sources: Tuple[Citation, ...]


@dataclass(frozen=True)
class Alert:
    code: str
    message: str
    sources: Tuple[Citation, ...] = ()


def encode(value):
    if isinstance(value, Quarter):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat().replace("+00:00", "Z")
    if isinstance(value, Decimal):
        return format(value, "f")
    if is_dataclass(value):
        # Preserve nested types for the encoders above.
        return {field.name: encode(getattr(value, field.name)) for field in fields(value)}
    if isinstance(value, dict):
        return {key: encode(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [encode(item) for item in value]
    return value
