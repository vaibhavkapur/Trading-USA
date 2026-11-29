"""Opt-in read-only research via the pinned official Alpaca MCP child process."""

import asyncio
import os
import sysconfig
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from .domain import POLICY, Account, Evidence, Positions, Quote
from .tools import ACCOUNT, POSITIONS, QUOTE, Refusal

ALLOWED = (QUOTE, ACCOUNT, POSITIONS)
SOURCE = "alpaca-mcp-2.4.1/paper/iex"


def normalize(name, symbol, result, now):
    stamp, data = None, None
    try:
        if result.isError:
            raise Refusal("tool_unavailable")
        envelope = result.structuredContent
        if envelope["_alpaca_mcp_security"]["tool_name"] != name:
            raise ValueError("wrong_tool")
        raw = envelope["data"]
        raw = raw.get("result", raw)
        if name == QUOTE:
            quote = raw["quotes"][symbol]
            stamp = datetime.fromisoformat(quote["t"])
            if stamp.utcoffset() is None:
                raise ValueError("missing_timezone")
            data = Quote(bid=str(quote["bp"]), ask=str(quote["ap"]))
        elif name == ACCOUNT:
            data = Account(cash=raw["cash"])
            stamp = now
        elif name == POSITIONS:
            if not isinstance(raw, list):
                raise ValueError("unsupported_positions")
            holdings = {}
            for position in raw:
                shares = Decimal(position["qty"])
                if (
                    not shares.is_finite()
                    or not 0 <= shares <= 10**9
                    or shares != shares.to_integral_value()
                    or position["symbol"] in holdings
                ):
                    raise ValueError("unsupported_positions")
                holdings[position["symbol"]] = int(shares)
            data = Positions(holdings=holdings)
            stamp = now
        else:
            raise Refusal("tool_forbidden")
        status = (
            "fresh"
            if 0 <= (now - stamp).total_seconds() <= POLICY.max_age_seconds
            else "stale"
        )
    except Refusal:
        status = "unavailable"
    except (ArithmeticError, KeyError, TypeError, ValueError, AttributeError):
        status, stamp, data = "invalid", None, None
    return Evidence(
        tool=name, symbol=symbol, source=SOURCE, as_of=stamp, data=data, status=status
    )


async def read_alpaca(symbol, discovery_only=False):
    if symbol not in POLICY.symbols:
        raise Refusal("unknown_symbol")
    try:
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
    except ImportError:
        raise Refusal("install_alpaca_extra") from None
    env = {k: os.getenv(k, "") for k in ("ALPACA_API_KEY", "ALPACA_SECRET_KEY")}
    if not all(env.values()):
        raise Refusal("paper_credentials_required")
    env.update(
        ALPACA_PAPER_TRADE="true",
        ALPACA_TOOLSETS="stock-data,account,trading",
        DATA_API_URL="https://data.alpaca.markets",
    )
    command = Path(sysconfig.get_path("scripts")) / "alpaca-mcp-server"
    params = StdioServerParameters(command=str(command), env=env)
    try:
        async with (
            asyncio.timeout(90),
            stdio_client(params) as pipes,
            ClientSession(*pipes) as session,
        ):
            await session.initialize()
            page = await session.list_tools()
            names = {t.name for t in page.tools}
            while page.nextCursor:
                page = await session.list_tools(cursor=page.nextCursor)
                names.update(t.name for t in page.tools)
            if discovery_only:
                return sorted(names.intersection(ALLOWED))
            evidence = []
            for name in ALLOWED:
                if name not in names:
                    evidence.append(
                        Evidence(
                            tool=name,
                            source=SOURCE,
                            symbol=symbol,
                            as_of=None,
                            data=None,
                            status="unavailable",
                        )
                    )
                    continue
                args = {"symbols": symbol, "feed": "iex"} if name == QUOTE else {}
                result = await session.call_tool(name, args)
                evidence.append(
                    normalize(name, symbol, result, datetime.now(timezone.utc))
                )
            return evidence
    except (ExceptionGroup, OSError, TimeoutError):
        raise Refusal("alpaca_transport_unavailable") from None
