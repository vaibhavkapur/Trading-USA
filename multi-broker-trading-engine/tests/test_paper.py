import json
import os

import httpx
import pytest

from multi_broker.domain import BrokerUnavailable, OrderIntent
from multi_broker.paper import AlpacaPaper


def test_paper_contract():
    intent = OrderIntent(
        client_order_id="paper-1",
        instrument={"symbol": "AAPL"},
        side="buy",
        quantity=2,
        order_type="limit",
        limit_price="9.00",
        session="extended",
    )
    calls = []

    def server(req):
        assert req.url.host == "paper-api.alpaca.markets"
        assert req.headers["APCA-API-KEY-ID"] == "test-key"
        calls.append(req.method)
        if req.url.path == "/v2/account":
            return httpx.Response(
                200,
                json={
                    "id": "acct",
                    "currency": "USD",
                    "status": "ACTIVE",
                    "cash": "1000",
                    "trading_blocked": False,
                    "account_blocked": False,
                },
            )
        if req.url.path == "/v2/positions":
            return httpx.Response(200, json=[{"symbol": "AAPL", "qty": "1"}])
        if req.method == "DELETE":
            assert req.url.path == "/v2/orders/abc"
            return httpx.Response(204)
        body = {
            "client_order_id": "paper-1",
            "symbol": "AAPL",
            "side": "buy",
            "type": "limit",
            "qty": "2",
            "time_in_force": "day",
            "limit_price": "9.00",
            "extended_hours": True,
        }
        if req.method == "POST":
            assert req.url.path == "/v2/orders" and json.loads(req.content) == body
        else:
            assert (
                req.url.path == "/v2/orders:by_client_order_id"
                and req.url.params["client_order_id"] == "paper-1"
            )
        return httpx.Response(
            200,
            json=body
            | {
                "asset_class": "us_equity",
                "id": "abc",
                "filled_qty": "1",
                "filled_avg_price": "8.75",
                "status": "canceled" if "DELETE" in calls else "partially_filled",
            },
        )

    broker = AlpacaPaper(
        "test-key", "test-secret", transport=httpx.MockTransport(server)
    )
    try:
        report = broker.submit(intent)
        assert str(report.filled_value) == "8.75"
        assert broker.status(intent) == report
        assert broker.cancel(intent, report).state == "canceled"
        assert broker.positions().positions == {"AAPL": 1}
    finally:
        broker.close()


@pytest.mark.parametrize("code", [302, 404, 422, 429, 503])
def test_failed_lookup_never_fabricates_state(code):
    broker = AlpacaPaper(
        "key",
        "secret",
        transport=httpx.MockTransport(
            lambda _: httpx.Response(code, headers={"Location": "https://example.org"})
        ),
    )
    try:
        with pytest.raises(BrokerUnavailable, match=str(code)):
            broker.status(
                OrderIntent(
                    client_order_id="a",
                    side="buy",
                    quantity=1,
                    instrument={"symbol": "AAPL"},
                )
            )
    finally:
        broker.close()


@pytest.mark.skipif(
    not all(os.getenv(k) for k in ("ALPACA_PAPER_KEY", "ALPACA_PAPER_SECRET"))
    or os.getenv("RUN_PAPER_SMOKE") != "1",
    reason="requires explicit read-only Alpaca paper smoke opt-in and credentials",
)
def test_opt_in_paper_account():
    broker = AlpacaPaper.from_env()
    try:
        assert broker.positions().cash_usd.is_finite()
    finally:
        broker.close()
