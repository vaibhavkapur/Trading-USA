"""Wire contracts, published as JSON Schema 2020-12 by make contracts."""

import json
from .common import HOME

S = {"type": "string", "minLength": 1}
N = {"type": "integer", "minimum": 0}
POS = {"type": "integer", "minimum": 1}
B = {"type": "boolean"}
OBJ = {"type": "object"}
SHA = {"type": "string", "pattern": "^[a-f0-9]{64}$"}
MODE = {"const": "simulation"}
ACCOUNT = {"const": "SIM-USD"}


def obj(properties, required=None, extra=False):
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties) if required is None else required,
        "additionalProperties": extra,
    }


def arr(items):
    return {"type": "array", "items": items}


def enum(*values):
    return {"enum": list(values)}


INTENT = obj(
    dict(
        symbol=enum("ALFA", "BRAV"),
        side=enum("buy", "sell"),
        quantity=POS,
        limit_cents=POS,
        algorithm=enum("TWAP", "VWAP", "POV"),
    )
)
ORDERS = dict(arr(INTENT), minItems=1, maxItems=8)
REQUESTS = {
    "propose": obj(
        dict(
            orders=ORDERS, mode=MODE, account=ACCOUNT, run_id=S, ttl_ms=POS, replaces=S
        ),
        ["orders"],
    ),
    "approve": obj(dict(proposal_id=S, proposal_hash=SHA)),
    "submit": obj(
        dict(approval_id=S, proposal_hash=SHA, mode=MODE),
        ["approval_id", "proposal_hash"],
    ),
    "research": obj(dict(prompt=dict(S, maxLength=500))),
    "switch": obj(dict(enabled=B)),
    "advance": obj(dict(milliseconds=POS)),
    "policy": obj(dict(expected_version=POS, limits=OBJ)),
    "market": obj(
        dict(
            symbol=S,
            sequence=POS,
            bid_cents=POS,
            ask_cents=POS,
            depth=obj({"EAST": N, "WEST": N}),
            checkpoint=B,
        ),
        ["symbol", "sequence", "bid_cents", "ask_cents", "depth"],
    ),
    **{
        op: obj(dict(order_id=S))
        for op in ("cancel", "confirm_cancel", "prepare", "recover")
    },
    "correct": obj(
        dict(order_id=S, fill_id=S, expected_hash=SHA, price_cents=POS, fee_cents=N)
    ),
    "deliver": obj(dict(order_id=S, fault=enum("disconnect", "reject")), ["order_id"]),
}
CONTRACTS = {
    "OrderIntent": INTENT,
    "InstrumentId": obj(
        dict(symbol=S, asset_class=S, currency=S, tick_cents=POS, lot=POS, venue=S)
    ),
    "MarketEvent": obj(
        dict(
            symbol=S,
            sequence=POS,
            at_ms=N,
            bid_cents=POS,
            ask_cents=POS,
            valid=B,
            source=S,
            depth=OBJ,
        )
    ),
    "DatasetManifest": obj(
        dict(
            schema_version={"const": 1},
            seed=N,
            source=S,
            entitlements=S,
            sha256=SHA,
            first_close=S,
            last_close=S,
            sessions=POS,
        )
    ),
    "RunManifest": obj(
        dict(
            strategy=S,
            dataset=OBJ,
            parameters=OBJ,
            split=arr(OBJ),
            code_hash=SHA,
            seed=N,
            output_hash=SHA,
            fees_bps=N,
            variants=POS,
        )
    ),
    "TradeProposal": obj(
        dict(
            id=S,
            schema_version={"const": 1},
            account=ACCOUNT,
            mode=MODE,
            orders=ORDERS,
            proposal_hash=SHA,
            expires_ms=POS,
            policy_version=POS,
            correlation_id=S,
        ),
        extra=True,
    ),
    "Approval": obj(
        dict(
            id=S,
            actor={"const": "approver"},
            proposal_hash=SHA,
            approved_ms=N,
            expires_ms=POS,
            account=ACCOUNT,
            mode=MODE,
            used=B,
        )
    ),
    "RiskDecision": obj(
        dict(
            schema_version={"const": 1},
            order_id=S,
            policy_version=POS,
            at_ms=N,
            allowed=B,
            reason_codes=arr(S),
            quote_sequence=POS,
        ),
        extra=True,
    ),
    "ExecutionMandate": obj(
        dict(
            id=S,
            quantity=POS,
            limit_cents=POS,
            algorithm=INTENT["properties"]["algorithm"],
            expires_ms=POS,
            targets=arr(N),
        ),
        extra=True,
    ),
    "RouteDecision": obj(
        dict(
            id=S,
            order_id=S,
            venue=enum("EAST", "WEST"),
            quantity=POS,
            price_cents=POS,
            slot=N,
            quote_sequence=POS,
            candidates=arr(OBJ),
        ),
        extra=True,
    ),
    "OrderEvent": obj(
        dict(
            schema_version={"const": 1},
            event_id=S,
            event_type=S,
            occurred_ms=N,
            recorded_ms=N,
            account=ACCOUNT,
            mode=MODE,
            actor=S,
            correlation_id=S,
            causation_id=S,
            kind=S,
            aggregate_id=S,
            aggregate_version=POS,
            previous_hash=SHA,
            payload=OBJ,
        ),
        extra=True,
    ),
    "Fill": obj(
        dict(
            id=S,
            type={"const": "fill"},
            order_id=S,
            child_id=S,
            symbol=S,
            side=enum("buy", "sell"),
            venue=S,
            at_ms=N,
            quantity=POS,
            price_cents=POS,
            fee_cents=N,
        )
    ),
    "PortfolioSnapshot": obj(
        dict(
            id=ACCOUNT,
            cash_cents=N,
            positions={"type": "object", "additionalProperties": N},
            fees_cents=N,
        )
    ),
    "ExecutionCost": obj(
        dict(
            parent_id=S,
            benchmark=S,
            benchmark_at_ms=N,
            filled=N,
            unfilled=N,
            fees_cents=N,
            quality=S,
        ),
        extra=True,
    ),
    "AdapterResult": obj(
        dict(
            component=S,
            status=enum("verified", "failed"),
            interface_version={"const": 1},
        ),
        extra=True,
    ),
}


def schema():
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "urn:trading-usa:flagship:v1",
        "$defs": CONTRACTS | {"command_" + k: v for k, v in REQUESTS.items()},
    }


if __name__ == "__main__":
    (HOME / "contracts/v1.json").write_text(json.dumps(schema(), indent=2) + "\n")
