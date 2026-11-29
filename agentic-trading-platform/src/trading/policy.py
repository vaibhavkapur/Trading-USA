import re
from datetime import timedelta
from decimal import Decimal

from pydantic import ValidationError

from .domain import POLICY, RiskDecision, TradeProposal, digest
from .tools import ACCOUNT, POSITIONS, QUOTE, Refusal


def intent(text):
    match = re.fullmatch(
        r"(?:please )?(buy|sell) ([1-9][0-9]{0,8}) shares? of ([a-z]{1,5}) at \$?([0-9]{1,8}(?:\.[0-9]{1,4})?)[.!]?",
        text.strip(),
        re.IGNORECASE,
    )
    if not match:
        raise Refusal("unsupported_order")
    side, qty, symbol, limit = match.groups()
    symbol = symbol.upper()
    if symbol not in POLICY.symbols:
        raise Refusal("unknown_symbol")
    return dict(symbol=symbol, side=side.lower(), qty=int(qty), limit=Decimal(limit))


def ready(evidence):
    for item in evidence:
        if item.status != "fresh":
            raise Refusal(f"{item.status}_{item.tool}")


def build(request, terms, evidence, now):
    ready(evidence)
    hashes = tuple(digest(e) for e in evidence)
    try:
        return TradeProposal(
            **terms,
            conversation=request.conversation,
            request_id=request.request_id,
            expiry=now + timedelta(seconds=POLICY.proposal_seconds),
            evidence_hashes=hashes,
            rationale="Operator requested a limit order against the cited replay snapshot.",
        )
    except ValidationError:
        raise Refusal("invalid_order_terms") from None


def evaluate(proposal, evidence, now):
    ready(evidence)
    facts = {e.tool: e.data for e in evidence}
    qty = proposal.qty
    order = qty * proposal.limit
    held = facts[POSITIONS].holdings.get(proposal.symbol, 0)
    projected = held + (qty if proposal.side == "buy" else -qty)
    exposure = abs(projected) * max(facts[QUOTE].ask, proposal.limit)
    reasons = []
    if now >= proposal.expiry:
        reasons.append("proposal_expired")
    if qty > POLICY.max_shares:
        reasons.append("share_limit")
    if order > POLICY.max_order_usd:
        reasons.append("order_notional")
    if proposal.side == "buy" and exposure > POLICY.max_symbol_usd:
        reasons.append("symbol_exposure")
    if projected < 0:
        reasons.append("insufficient_shares")
    if proposal.side == "buy" and order > facts[ACCOUNT].cash:
        reasons.append("insufficient_cash")
    return RiskDecision(
        allowed=not reasons,
        reasons=tuple(reasons),
        policy_hash=digest(POLICY),
        order_usd=order,
        projected_symbol_usd=exposure,
    )
