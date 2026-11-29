"""Exercise the same REST handlers as the localhost server, with no network."""

import tempfile
from datetime import datetime
from pathlib import Path

import httpx

from .api import create_app
from .config import MARKET
from .engine import Engine


async def demo():
    instant = datetime.fromisoformat(MARKET["as_of_utc"]).timestamp()
    with tempfile.TemporaryDirectory() as folder:
        engine = Engine(Path(folder), clock=lambda: instant)
        try:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=create_app(engine)),
                base_url="http://localhost",
            ) as client:

                async def call(method, path, **kwargs):
                    response = await client.request(method, "/v1/" + path, **kwargs)
                    return response.raise_for_status().json()

                orders = {}
                for broker, symbol, kind, limit in [
                    ("alpaca", "DEMO", "market", None),
                    ("tradier", "PART", "market", None),
                    ("ibkr", "LOST", "limit", "30.00"),
                ]:
                    order_id = f"demo-{broker}"
                    intent = {
                        "client_order_id": order_id,
                        "instrument": {"symbol": symbol},
                        "side": "buy",
                        "quantity": 4,
                        "broker": broker,
                        "order_type": kind,
                        "limit_price": limit,
                    }
                    initial = await call("POST", "orders", json=intent)
                    states = [initial["state"]]
                    endpoint = {"tradier": "cancel", "ibkr": "reconcile"}.get(broker)
                    if endpoint:
                        final = await call("POST", f"orders/{order_id}/{endpoint}")
                        states.append(final["state"])
                    orders[broker] = states
                accounts = {}
                for broker in orders:
                    account = await call("GET", f"accounts/{broker}")
                    accounts[broker] = {
                        "cash_usd": account["observed"]["cash_usd"],
                        "positions": account["observed"]["positions"],
                        "cash_difference_usd": account["difference"][
                            "cash_difference_usd"
                        ],
                        "position_differences": account["difference"][
                            "position_differences"
                        ],
                    }
                events = await call("GET", "events")
                return {
                    "schema_version": 1,
                    "orders": orders,
                    "accounts": accounts,
                    "submit_attempts": sum(
                        e["kind"] == "dispatch_claimed" and e["command"] == "submit"
                        for e in events
                    ),
                    "fill_events": sum(e["kind"] == "fill" for e in events),
                }
        finally:
            engine.close()
