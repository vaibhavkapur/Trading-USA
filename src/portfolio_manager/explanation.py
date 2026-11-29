"""Ground all displayed claims in the reviewed proposal; models rank fact IDs."""

import json
from http.client import HTTPConnection, HTTPException

from .domain import Rejected, require


def facts(proposal):
    t, projection = proposal.target, proposal.projection
    top = max((s for s in t.weights if s != "CASH"), key=lambda s: t.weights[s])
    return {
        "allocation": f"{t.method.replace('_', ' ').capitalize()} assigns {top} the largest risky weight ({t.weights[top]:.2%}).",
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
