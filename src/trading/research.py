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
    digest,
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


def citations(facts):
    return [{"id": digest(e), **e.model_dump(mode="json")} for e in facts]


def report(symbol, facts):
    quote = next(e for e in facts if e.tool == QUOTE)
    if quote.status == "fresh":
        summary = (
            f"{symbol} bid is USD {quote.data.bid} and ask is USD {quote.data.ask}."
        )
    else:
        summary = f"The {symbol} quote is {quote.status}."
    return {
        "version": 1,
        "symbol": symbol,
        "summary": summary,
        "citations": citations(facts),
    }
