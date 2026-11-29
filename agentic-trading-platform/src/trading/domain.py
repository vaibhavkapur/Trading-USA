"""Version-one application contracts. All prices and cash amounts are USD."""

import json
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)

from .tools import resource


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    version: Literal[1] = 1


def utc(value: datetime):
    return value.astimezone(timezone.utc)


Instant = Annotated[AwareDatetime, AfterValidator(utc)]
Symbol = Annotated[str, Field(pattern=r"^[A-Z]{1,5}$")]
Price = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=4)]
Cash = Annotated[Decimal, Field(ge=0, max_digits=16, decimal_places=4)]
Shares = Annotated[int, Field(strict=True, ge=0, le=10**9)]
Key = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")]


class Policy(Contract):
    symbols: tuple[Symbol, ...]
    max_shares: int
    max_order_usd: Price
    max_symbol_usd: Price
    max_age_seconds: int
    proposal_seconds: int
    approval_seconds: int


POLICY = Policy.model_validate(resource("config/policy-v1.json"))


class Quote(Contract):
    bid: Price
    ask: Price

    @model_validator(mode="after")
    def spread(self):
        if self.ask < self.bid:
            raise ValueError("crossed_quote")
        return self


class Account(Contract):
    cash: Cash


class Positions(Contract):
    holdings: dict[Symbol, Shares]


class News(Contract):
    event: Literal["earnings_scheduled", "no_scheduled_event"]


class ResearchRequest(Contract):
    conversation: Key
    text: str = Field(min_length=1, max_length=256)


class Evidence(Contract):
    tool: str
    source: str
    symbol: Symbol
    as_of: Instant | None
    status: Literal["fresh", "stale", "unavailable", "invalid"]
    data: Quote | Positions | Account | News | None


class Envelope(Contract):
    version: Literal[1]
    as_of: Instant
    data: dict


def digest(value: Contract):
    canonical = json.dumps(
        value.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
    )
    return sha256(canonical.encode()).hexdigest()


class ProposalRequest(ResearchRequest):
    request_id: Key


class TradeProposal(Contract):
    conversation: Key
    request_id: Key
    symbol: Symbol
    side: Literal["buy", "sell"]
    qty: Annotated[int, Field(strict=True, gt=0, le=10**9)]
    limit: Price
    expiry: Instant
    rationale: str
    evidence_hashes: tuple[str, ...]


class RiskDecision(Contract):
    allowed: bool
    reasons: tuple[str, ...]
    policy_hash: str
    order_usd: Decimal
    projected_symbol_usd: Decimal


class Approval(Contract):
    proposal_hash: str
    expiry: Instant


class ExecutionEvent(Contract):
    client_order_id: str
    status: Literal["filled", "cancelled", "unknown"]
    filled_qty: Shares | None
    fill_price: Price | None
