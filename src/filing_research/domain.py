from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional
import re


class ResearchError(ValueError):
    """An operator-visible failure for invalid inputs or unavailable sources."""


def utc(value: str) -> datetime:
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if stamp.utcoffset() is None:
            raise ValueError
        return stamp.astimezone(timezone.utc)
    except (AttributeError, ValueError) as exc:
        raise ResearchError("Expected an ISO timestamp with a UTC offset") from exc


def cik(value: str) -> str:
    if not re.fullmatch(r"[0-9]{1,10}", str(value)) or int(value) == 0:
        raise ResearchError("Invalid CIK")
    return str(value).zfill(10)


@dataclass(frozen=True)
class Company:
    cik: str
    ticker: str
    name: str


@dataclass(frozen=True)
class Filing:
    accession: str
    form: str
    accepted_at: datetime
    filed: date
    period: date
    source_url: str

    @property
    def amended(self) -> bool:
        return self.form.endswith("/A")


@dataclass(frozen=True)
class Chunk:
    id: str
    filing: Filing
    section: str
    text: str
    text_hash: str
    source_url: str


@dataclass(frozen=True)
class FinancialFact:
    id: str
    filing: Filing
    concept: str
    unit: str
    start: Optional[date]
    end: date
    value: Decimal
    filed_at: date


@dataclass(frozen=True)
class Claim:
    text: str
    evidence_ids: tuple[str, ...]
