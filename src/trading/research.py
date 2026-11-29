import re
from datetime import datetime

from pydantic import ValidationError

from .domain import (
    POLICY,
    Account,
    Envelope,
    Evidence,
    News,
    Positions,
    Quote,
    ResearchRequest,
)
from .tools import ACCOUNT, NEWS, POSITIONS, QUOTE, Refusal, Registry

SCHEMAS = {QUOTE: Quote, POSITIONS: Positions, ACCOUNT: Account, NEWS: News}


def ticker(request: ResearchRequest):
    match = re.fullmatch(
        r"(?:please )?(?:research|look up|give me a quote for) \$?([a-z]{1,5})[?.!]?",
        request.text.strip(),
        re.I,
    )
    if not match:
        raise Refusal("unsupported_request")
    symbol = match[1].upper()
    if symbol not in POLICY.symbols:
        raise Refusal("unknown_symbol")
    return symbol


def snapshot(
    registry: Registry, symbol: str, now: datetime, source: str, tools=SCHEMAS
):
    evidence = []
    for tool in tools:
        stamp, data = None, None
        try:
            args = {"symbol": symbol} if tool in (QUOTE, NEWS) else {}
            raw = registry.read(tool, args)
            env = Envelope.model_validate(raw["structuredContent"])
            stamp = env.as_of
            data = SCHEMAS[tool].model_validate(env.data)
            age = (now - stamp).total_seconds()
            status = "fresh" if 0 <= age <= POLICY.max_age_seconds else "stale"
        except Refusal:
            status = "unavailable"
        except (ValidationError, TypeError, KeyError, ValueError):
            status = "invalid"
        evidence.append(
            Evidence(
                tool=tool,
                source=source,
                symbol=symbol,
                as_of=stamp,
                status=status,
                data=data,
            )
        )
    return evidence
