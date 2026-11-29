"""Replay v1. All times represent known instants, prices are USD per contract."""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Price = Annotated[Decimal, Field(ge=0, le=1, decimal_places=4)]
Quantity = Annotated[Decimal, Field(ge=0, max_digits=18, decimal_places=2)]
Outcome = Literal["yes", "no", "void", "ambiguous"]


def utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("explicit timezone required")
    return value.astimezone(timezone.utc)


Instant = Annotated[datetime, AfterValidator(utc)]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Event(Record):
    id: Text
    title: Text
    exhaustive_exclusive: bool = False


class MarketContract(Record):
    ticker: Text
    event_id: Text
    title: Text
    rule: Text
    settlement_source: Text
    close_at: Instant
    payout_usd: Literal["1.00"]


class QuoteSnapshot(Record):
    ticker: Text
    observed_at: Instant
    available_at: Instant
    yes_bid: Price | None
    yes_ask: Price | None
    bid_depth: Quantity
    ask_depth: Quantity
    volume_contracts: Quantity

    @model_validator(mode="after")
    def valid_book(self) -> Self:
        if self.available_at < self.observed_at:
            raise ValueError("receipt precedes observation")
        for price, depth in (
            (self.yes_bid, self.bid_depth),
            (self.yes_ask, self.ask_depth),
        ):
            if (price is None) != (depth == 0):
                raise ValueError("missing price requires zero depth and vice versa")
        if (
            self.yes_bid is not None
            and self.yes_ask is not None
            and self.yes_bid > self.yes_ask
        ):
            raise ValueError("crossed book")
        return self


class Resolution(Record):
    ticker: Text
    outcome: Outcome
    resolved_at: Instant
    source: Text


class Provenance(Record):
    dataset: Text
    origin: Literal["synthetic"]
    entitlement: Text
    seed: int | None


class Replay(Record):
    schema_version: Literal[1]
    provenance: Provenance
    as_of: Instant
    events: list[Event] = Field(min_length=1)
    contracts: list[MarketContract] = Field(min_length=1)
    quotes: list[QuoteSnapshot]
    resolutions: list[Resolution]

    @model_validator(mode="after")
    def references(self) -> Self:
        def unique(items):
            keys = list(items)
            if len(set(keys)) != len(keys):
                raise ValueError("duplicate record identity")
            return set(keys)

        events = unique(e.id for e in self.events)
        tickers = unique(m.ticker for m in self.contracts)
        unique((q.ticker, q.observed_at, q.available_at) for q in self.quotes)
        unique(r.ticker for r in self.resolutions)
        if any(m.event_id not in events for m in self.contracts):
            raise ValueError("unknown event")
        if any(row.ticker not in tickers for row in [*self.quotes, *self.resolutions]):
            raise ValueError("unknown contract")
        sources = {m.ticker: m.settlement_source for m in self.contracts}
        if any(r.source != sources[r.ticker] for r in self.resolutions):
            raise ValueError("resolution source differs from contract rules")
        return self


class Policy(Record):
    schema_version: Literal[1]
    lead_minutes: int = Field(gt=0)
    max_quote_age_minutes: int = Field(ge=0)
    min_side_depth: Quantity = Field(gt=0)
    max_spread_usd: Price
    bin_count: int = Field(ge=1, le=100)
    log_loss_epsilon: float = Field(gt=0, lt=0.5)


def payout(
    side: Literal["yes", "no"], outcome: Outcome, contracts: Decimal
) -> Decimal | None:
    """Cash paid on a determinate binary settlement, before fees or cost basis."""
    if side not in ("yes", "no") or outcome not in ("yes", "no", "void", "ambiguous"):
        raise ValueError("unknown settlement value")
    if not contracts.is_finite() or contracts < 0:
        raise ValueError("invalid contract quantity")
    if outcome in ("void", "ambiguous"):
        return None
    return contracts * Decimal(side == outcome)
