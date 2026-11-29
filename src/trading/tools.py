"""Read-only MCP discovery and deterministic replay transport."""

import json
from copy import deepcopy
from pathlib import Path
from typing import Protocol

ROOT = Path(__file__).parent
QUOTE = "get_stock_latest_quote"
ACCOUNT = "get_account_info"
POSITIONS = "get_all_positions"
NEWS = "get_news"
READS = frozenset({QUOTE, ACCOUNT, POSITIONS, NEWS})
PROTOCOL = "2025-06-18"


class Refusal(ValueError):
    """A stable, operator-visible reason code."""


def resource(relative):
    return json.loads((ROOT / relative).read_text())


class Transport(Protocol):
    def request(self, method: str, params: dict) -> dict: ...


class Registry:
    def __init__(self, transport: Transport, allowed=READS):
        self.transport = transport
        self.allowed = READS.intersection(allowed)
        self.names = set()
        params = {}
        cursors = set()
        while True:
            page = transport.request("tools/list", params)
            self.names.update(
                t["name"] for t in page["tools"] if t["name"] in self.allowed
            )
            cursor = page.get("nextCursor")
            if not cursor:
                break
            if cursor in cursors:
                raise Refusal("invalid_discovery_cursor")
            cursors.add(cursor)
            params = {"cursor": cursor}

    def read(self, name, arguments):
        if name not in self.allowed:
            raise Refusal("tool_forbidden")
        if name not in self.names:
            raise Refusal("tool_unavailable")
        result = self.transport.request(
            "tools/call", {"name": name, "arguments": arguments}
        )
        if result.get("isError"):
            raise Refusal("tool_unavailable")
        return result


class ReplayServer:
    """In-process implementation of the MCP list/call methods used by research."""

    def __init__(self):
        self.tape = resource("fixtures/session-v1.json")

    def request(self, method, params):
        if method == "tools/list":
            return {"tools": [{"name": name} for name in sorted(READS)]}
        if method != "tools/call":
            raise Refusal("unknown_method")
        name, args = params["name"], params["arguments"]
        symbol = args.get("symbol")
        tape = self.tape
        if name == QUOTE:
            data = tape["quotes"].get(symbol)
        elif name == NEWS:
            data = {"event": tape["news"][symbol]} if symbol in tape["news"] else None
        elif name == ACCOUNT:
            data = {"cash": tape["cash"]}
        elif name == POSITIONS:
            data = {"holdings": tape["positions"]}
        else:
            raise Refusal("tool_forbidden")
        if data is None:
            return {"isError": True}
        return {
            "structuredContent": {
                "version": tape["version"],
                "as_of": tape["as_of"],
                "data": deepcopy(data),
            }
        }
