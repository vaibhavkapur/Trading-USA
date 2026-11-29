import asyncio
import json
import subprocess
import sys
from pathlib import Path

import httpx

from trading.api import create_app
from trading.demo import demo
from trading.tools import resource

PROJECT = Path(__file__).resolve().parents[1]


def test_demo_golden():
    assert demo() == resource("fixtures/expected-demo-v1.json")


def test_rejection_corpus():
    outcome = subprocess.run(
        [sys.executable, str(PROJECT / "scripts" / "evaluate.py")],
        capture_output=True,
        text=True,
    )
    assert outcome.returncode == 0, outcome.stdout + outcome.stderr
    assert json.loads(outcome.stdout)["total"] >= 17


def test_http_history_and_viewer(tmp_path):
    async def exercise():
        transport = httpx.ASGITransport(app=create_app(tmp_path / "api.sqlite"))
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test"
        ) as client:
            assert (
                await client.post(
                    "/v1/research", json={"conversation": "a", "text": "Research AAPL"}
                )
            ).json()["citations"]
            draft = {
                "conversation": "a",
                "request_id": "one",
                "text": "Buy 3 shares of AAPL at 100",
            }
            result = (await client.post("/v1/proposals", json=draft)).json()
            assert (await client.post("/v1/proposals", json=draft)).json() == result
            assert (
                await client.post("/v1/proposals", json={**draft, "side": "sell"})
            ).status_code == 422
            assert (
                await client.post(
                    "/v1/research", json={"conversation": "a", "text": "Research FAKE"}
                )
            ).status_code == 409
            assert (await client.get("/v1/history/a")).json()["events"][-1][
                "kind"
            ] == "rejected"
            assert (
                "get_stock_latest_quote" in (await client.get("/?conversation=a")).text
            )
            for name in ("approve", "submit", "switch"):
                assert (await client.post("/v1/" + name)).status_code == 404

    asyncio.run(exercise())
