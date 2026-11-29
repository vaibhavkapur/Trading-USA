import asyncio
import json
from pathlib import Path

import httpx

from multi_broker.api import create_app
from multi_broker.demo import demo
from multi_broker.engine import Engine


def test_expected_demo():
    expected = json.loads(
        (
            Path(__file__).resolve().parents[1] / "fixtures/expected-demo.json"
        ).read_text()
    )
    assert asyncio.run(demo()) == expected


def test_errors_stream_reconnect_and_status(tmp_path):
    async def scenario(engine):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_app(engine)),
            base_url="http://localhost",
        ) as client:
            order = {
                "client_order_id": "once",
                "instrument": {"symbol": "DEMO"},
                "quantity": 1,
                "side": "buy",
            }
            assert (await client.get("/v1/brokers")).json()["mode"] == "fixtures"
            assert (await client.get("/v1/orders/once")).status_code == 404
            assert (
                await client.post("/v1/orders", json=order | {"quantity": 0})
            ).status_code == 422
            assert (await client.post("/v1/orders", json=order)).json()[
                "state"
            ] == "filled"
            assert (
                await client.post("/v1/orders", json=order | {"quantity": 2})
            ).status_code == 409
            assert (
                await client.post(
                    "/v1/orders",
                    json=order | {"broker": "ibkr", "client_order_id": "bad"},
                )
            ).status_code == 422
            assert (await client.get("/v1/orders/once")).json()["fills"][0][
                "quantity"
            ] == 1
            events = (await client.get("/v1/events")).json()
            stream = await client.get(
                "/v1/events/stream?follow=false", headers={"Last-Event-ID": "1"}
            )
            assert stream.headers["content-type"].startswith("text/event-stream")
            assert [
                json.loads(line[6:])
                for line in stream.text.splitlines()
                if line.startswith("data: ")
            ] == events[1:]
            assert (await client.post("/v1/outbox/drain")).json() == []

    engine = Engine(tmp_path)
    try:
        asyncio.run(scenario(engine))
    finally:
        engine.close()
