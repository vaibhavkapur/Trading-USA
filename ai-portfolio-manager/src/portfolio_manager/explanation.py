"""Ground all displayed claims in the reviewed proposal; models rank fact IDs."""

import json
from http.client import HTTPConnection, HTTPException

from .domain import Rejected, require


def facts(proposal):
    t, projection = proposal.target, proposal.projection
    risky = {s: w for s, w in t.weights.items() if s != "CASH"}
    largest = max(risky.values())
    leaders = [s for s, w in risky.items() if f"{w:.2%}" == f"{largest:.2%}"]
    allocation = (
        f"The largest risky target is {leaders[0]} at {largest:.2%}."
        if len(leaders) == 1
        else f"{', '.join(leaders)} share the largest displayed risky weight of {largest:.2%}."
    )
    objective = {
        "minimum_variance": "The optimizer minimizes estimated portfolio variance within the policy limits.",
        "equal_weight": "The optimizer minimizes deviations from equal risky-asset weights within the policy limits.",
        "risk_budget": "The optimizer fits the risk-budget reference to the policy limits.",
    }[t.method]
    return {
        "objective": objective,
        "allocation": allocation,
        "drift": f"Maximum absolute drift is {proposal.drift.max_drift:.2%} against a {proposal.drift.threshold:.2%} threshold.",
        "cost": f"The {len(proposal.orders)} proposed orders incur ${projection.total_fees:,.2f} in simulated fees.",
        "risk": f"Estimated annual volatility is {t.annual_volatility:.2%}. {t.expected_return_assumption}",
        "turnover": f"One-way turnover is {projection.turnover:.2%} of starting NAV.",
    }


def ranked_explanation(proposal, model=None):
    evidence = facts(proposal)
    if model is None:
        return {"source": "deterministic", "sentences": list(evidence.values())}
    schema = {
        "type": "object",
        "properties": {
            "order": {
                "type": "array",
                "items": {"type": "string", "enum": list(evidence)},
            }
        },
        "required": ["order"],
        "additionalProperties": False,
    }
    payload = {
        "model": model,
        "stream": False,
        "format": schema,
        "options": {"temperature": 0},
        "messages": [
            {
                "role": "user",
                "content": "Order all fact IDs once for a reviewer, most material first. "
                + json.dumps(evidence),
            }
        ],
    }
    conn = HTTPConnection("127.0.0.1", 11434, timeout=20)
    try:
        conn.request(
            "POST",
            "/api/chat",
            json.dumps(payload),
            {"Content-Type": "application/json"},
        )
        response = conn.getresponse()
        require(response.status == 200, "local explanation model unavailable")
        content = json.loads(json.loads(response.read(65536))["message"]["content"])
        order = content["order"]
        require(
            set(content) == {"order"}
            and isinstance(order, list)
            and sorted(order) == sorted(evidence),
            "model returned unsupported fact IDs",
        )
    except (OSError, HTTPException, ValueError, TypeError, KeyError) as exc:
        raise Rejected(f"local explanation rejected: {exc}") from exc
    finally:
        conn.close()
    return {"source": f"ollama/{model}", "sentences": [evidence[k] for k in order]}
