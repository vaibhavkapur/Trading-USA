"""ASGI requests exercise the real middleware and authentication without a TCP socket."""

import asyncio
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from desk.api import create_app, credentials
from desk.common import DeskError


class API(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.app = create_app(self.root)
        self.tokens = credentials(self.root)

    def request(self, path, body=None, role=None, headers=None):
        async def send_request():
            data = json.dumps(body).encode() if body is not None else b""
            fields = {
                "host": "localhost",
                "content-type": "application/json",
                "content-length": str(len(data)),
                "idempotency-key": "test",
                **(headers or {}),
            }
            if role:
                fields["authorization"] = "Bearer " + self.tokens[role]
            sent = False

            async def receive():
                nonlocal sent
                if not sent:
                    sent = True
                    return {"type": "http.request", "body": data, "more_body": False}
                await asyncio.Event().wait()

            events = []

            async def send(e):
                events.append(e)

            scope = dict(
                type="http",
                asgi={"version": "3.0", "spec_version": "2.4"},
                method="POST" if body is not None else "GET",
                scheme="http",
                path="/api/v1" + path,
                raw_path=("/api/v1" + path).encode(),
                query_string=b"",
                headers=[(k.encode(), v.encode()) for k, v in fields.items()],
                client=("127.0.0.1", 123),
                server=("localhost", 80),
                http_version="1.1",
            )
            await self.app(scope, receive, send)
            return events[0]["status"], json.loads(
                b"".join(e.get("body", b"") for e in events[1:])
            )

        return asyncio.run(send_request())

    def test_authority_and_wire_errors(self):
        self.assertEqual(self.request("/health/ready")[0], 200)
        self.assertEqual(self.request("/risk/kill-switch", {"enabled": True})[0], 401)
        self.assertEqual(
            self.request("/risk/kill-switch", {"enabled": True}, "researcher")[0], 403
        )
        self.assertEqual(
            self.request("/risk/kill-switch", {"enabled": "false"}, "operator")[0], 422
        )
        self.assertEqual(
            self.request(
                "/risk/kill-switch",
                {"enabled": True},
                "operator",
                {"origin": "https://outside.invalid"},
            )[0],
            403,
        )
        self.assertTrue(
            self.request("/risk/kill-switch", {"enabled": True}, "operator")[1]["kill"]
        )
        self.assertEqual(
            self.request("/risk/kill-switch", {"enabled": False}, "operator")[1][
                "error"
            ],
            "IDEMPOTENCY_CONFLICT",
        )
        self.assertEqual(self.request("/portfolios/OTHER")[0], 404)
        self.assertEqual(self.request("/integrations/unknown")[0], 404)
        self.assertEqual(
            self.request("/orders", {"mode": "live"}, "operator")[1]["error"],
            "MODE_MISMATCH",
        )

    def test_non_simulation_profile_fails_closed(self):
        with (
            patch.dict(os.environ, TRADING_MODE="live"),
            self.assertRaisesRegex(DeskError, "MODE_MISMATCH"),
        ):
            create_app(self.root)
