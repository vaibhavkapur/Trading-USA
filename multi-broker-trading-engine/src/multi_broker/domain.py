"""Schema v1. Quantities are whole shares and all money is USD."""

from decimal import Decimal
from typing import Annotated, Literal, Protocol, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

Broker = Literal["alpaca", "tradier", "ibkr"]
Asset = Literal["equity", "etf"]
OrderType = Literal["market", "limit"]
Session = Literal["regular", "extended"]
State = Literal[
    "open", "partially_filled", "filled", "canceled", "rejected", "pending_cancel"
]
ClientID = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,48}$")]
Money = Annotated[
    Decimal, Field(ge=0, max_digits=24, decimal_places=12, allow_inf_nan=False)
]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    schema_version: Literal[1] = 1


class InstrumentId(Contract):
    symbol: str = Field(pattern=r"^[A-Z][A-Z0-9.]{0,9}$")
    asset_class: Asset = "equity"


class OrderIntent(Contract):
    client_order_id: ClientID
    instrument: InstrumentId
    side: Literal["buy", "sell"]
    quantity: int = Field(strict=True, gt=0, le=1_000_000)
    order_type: OrderType = "market"
    session: Session = "regular"
    limit_price: Decimal | None = Field(
        default=None, gt=0, max_digits=10, decimal_places=2
    )
    broker: Broker | None = None

    @model_validator(mode="after")
    def validate_price(self) -> Self:
        if (self.order_type == "limit") != (self.limit_price is not None):
            raise ValueError(
                "limit orders require a limit price and market orders omit it"
            )
        return self


class BrokerCapabilities(Contract):
    assets: tuple[Asset, ...]
    order_types: tuple[OrderType, ...]
    extended_limits: bool
    calls_per_minute: int = Field(gt=0)

    def supports(self, intent: OrderIntent) -> bool:
        return (
            intent.instrument.asset_class in self.assets
            and intent.order_type in self.order_types
            and (
                intent.session == "regular"
                or self.extended_limits
                and intent.order_type == "limit"
            )
        )


class BrokerOrderMapping(Contract):
    client_order_id: ClientID
    broker: Broker
    broker_order_id: str = Field(min_length=1)


class Report(BrokerOrderMapping):
    state: State
    filled_quantity: int = Field(strict=True, ge=0)
    filled_value: Money
    reason: str | None = None


class Fill(Contract):
    """Delta between two cumulative broker executions, keyed by cumulative quantity."""

    client_order_id: ClientID
    cumulative_quantity: int
    quantity: int
    value_usd: Money


class AccountSnapshot(Contract):
    cash_usd: Decimal = Field(allow_inf_nan=False)
    positions: dict[str, Decimal]


class ReconciliationDiff(Contract):
    broker: Broker
    cash_difference_usd: Decimal
    position_differences: dict[str, Decimal]


class Adapter(Protocol):
    def submit(self, intent: OrderIntent) -> Report: ...
    def cancel(self, intent: OrderIntent, mapping: BrokerOrderMapping) -> Report: ...
    def status(self, intent: OrderIntent) -> Report: ...
    def positions(self) -> AccountSnapshot: ...


class EngineError(Exception):
    def __init__(self, code: str, detail: str, http_status: int = 409):
        super().__init__(detail)
        self.code, self.http_status = code, http_status


class BrokerUnavailable(Exception):
    """Broker outcome cannot be established from the response."""
