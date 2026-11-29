"""Alpaca Trading API v2, fixed paper HTTPS origin and zero transport retries."""

import os
from decimal import Decimal, DecimalException
from urllib.parse import quote

import httpx

from .domain import (
    AccountSnapshot,
    BrokerOrderMapping,
    BrokerUnavailable,
    OrderIntent,
    Report,
)

PAPER_URL = "https://paper-api.alpaca.markets"
STATES = {
    "accepted": "open",
    "pending_new": "open",
    "new": "open",
    "partially_filled": "partially_filled",
    "pending_cancel": "pending_cancel",
    "filled": "filled",
    "canceled": "canceled",
    "expired": "canceled",
    "rejected": "rejected",
}


class AlpacaPaper:
    def __init__(self, key: str, secret: str, *, transport=None):
        if not key or not secret:
            raise ValueError("Alpaca paper credentials required")
        self.client = httpx.Client(
            base_url=PAPER_URL,
            timeout=5,
            follow_redirects=False,
            trust_env=False,
            headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret},
            transport=transport,
        )

    @classmethod
    def from_env(cls):
        return cls(
            os.getenv("ALPACA_PAPER_KEY", ""), os.getenv("ALPACA_PAPER_SECRET", "")
        )

    def close(self):
        self.client.close()

    def _request(self, method, path, **kwargs):
        try:
            response = self.client.request(method, path, **kwargs)
            response.raise_for_status()
            return None if response.status_code == 204 else response.json()
        except httpx.HTTPStatusError as exc:
            raise BrokerUnavailable(
                f"Alpaca returned HTTP {exc.response.status_code}"
            ) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise BrokerUnavailable("Alpaca transport or decoding failure") from exc

    @staticmethod
    def _report(order, intent):
        try:
            qty = Decimal(order["filled_qty"])
            price = Decimal(order["filled_avg_price"]) if qty else Decimal(0)
            limit = order.get("limit_price")
            if (
                qty != int(qty)
                or order["client_order_id"] != intent.client_order_id
                or order["symbol"] != intent.instrument.symbol
                or order["side"] != intent.side
                or order["asset_class"] != "us_equity"
                or Decimal(order["qty"]) != intent.quantity
                or order["type"] != intent.order_type
                or order["time_in_force"] != "day"
                or order["extended_hours"] is not (intent.session == "extended")
                or (Decimal(limit) if limit is not None else None) != intent.limit_price
            ):
                raise ValueError("unexpected order identity")
            return Report(
                client_order_id=order["client_order_id"],
                broker="alpaca",
                broker_order_id=order["id"],
                state=STATES[order["status"]],
                filled_quantity=int(qty),
                filled_value=qty * price,
                reason=order["status"]
                if order["status"] in ("expired", "rejected")
                else None,
            )
        except (
            KeyError,
            TypeError,
            DecimalException,
            ValueError,
            OverflowError,
        ) as exc:
            raise BrokerUnavailable(
                "Unrecognized or inconsistent Alpaca order response"
            ) from exc

    def submit(self, intent: OrderIntent) -> Report:
        payload = {
            "client_order_id": intent.client_order_id,
            "symbol": intent.instrument.symbol,
            "side": intent.side,
            "qty": str(intent.quantity),
            "type": intent.order_type,
            "time_in_force": "day",
            "extended_hours": intent.session == "extended",
        }
        if intent.limit_price is not None:
            payload["limit_price"] = str(intent.limit_price)
        return self._report(self._request("POST", "/v2/orders", json=payload), intent)

    def status(self, intent: OrderIntent) -> Report:
        result = self._request(
            "GET",
            "/v2/orders:by_client_order_id",
            params={"client_order_id": intent.client_order_id},
        )
        return self._report(result, intent)

    def cancel(self, intent: OrderIntent, mapping: BrokerOrderMapping) -> Report:
        self._request("DELETE", "/v2/orders/" + quote(mapping.broker_order_id, safe=""))
        return self.status(intent)

    def account(self):
        data = self._request("GET", "/v2/account")
        try:
            if (
                not data["id"]
                or data["currency"] != "USD"
                or data["status"] != "ACTIVE"
                or data["trading_blocked"]
                or data["account_blocked"]
            ):
                raise ValueError("account restrictions")
            return data["id"], Decimal(data["cash"])
        except (ValueError, KeyError, TypeError, DecimalException) as exc:
            raise BrokerUnavailable(
                "Paper account must be active, unrestricted and denominated in USD"
            ) from exc

    def positions(self) -> AccountSnapshot:
        _, cash = self.account()
        rows = self._request("GET", "/v2/positions")
        try:
            return AccountSnapshot(
                cash_usd=cash,
                positions={row["symbol"]: Decimal(row["qty"]) for row in rows},
            )
        except (ValueError, TypeError, KeyError, DecimalException) as exc:
            raise BrokerUnavailable("Invalid Alpaca account snapshot") from exc
