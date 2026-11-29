"""Checkpointed orchestration. All approval paths share the same decision gate."""

from dataclasses import asdict

from .domain import (
    DecisionRecord,
    ExperimentSpec,
    Hypothesis,
    ResearchError,
    ResearchTicket,
    RiskReview,
    RunManifest,
    require,
)
from .evidence import propose, retrieve
from .experiment import run_experiment
from .reviews import evaluate, risk_review


def stages(history):
    return {e["stage"]: e["payload"] for e in history if e["stage"] != "failure"}


def restore(data):
    return ResearchTicket(**dict(data, spec=ExperimentSpec(**data["spec"])))


def gate(reviews):
    return all(RiskReview(**reviews[role]).passed for role in ("risk", "evaluation"))


def status(state):
    if "decision" in state:
        return state["decision"]["outcome"]
    if "reviews" in state and gate(state["reviews"]):
        return "awaiting_human_review"
    return "in_progress"


def independent_reviews(ticket, state):
    hypothesis = Hypothesis(**state["hypothesis"])
    run = RunManifest(**state["run"])
    return {
        "risk": asdict(risk_review(ticket, state["evidence"], hypothesis, run)),
        "evaluation": asdict(evaluate(ticket, run)),
    }


def advance(store, ticket_id):
    history = store.known(ticket_id)
    state = stages(history)
    request = restore(state["ticket"])

    def checkpoint(stage, actor, compute):
        if stage in state:
            return
        try:
            value = compute()
        except ResearchError as exc:
            store.append(ticket_id, "failure", actor, {"at_stage": stage, "message": str(exc)}, history)
            raise
        event = store.append(ticket_id, stage, actor, value, history)
        history.append(event)
        state[stage] = value

    checkpoint("evidence", "filing-and-market-agents", lambda: retrieve(request))
    checkpoint("hypothesis", "hypothesis-registry", lambda: asdict(propose(state["evidence"])))
    checkpoint(
        "run",
        "experiment-runner",
        lambda: asdict(run_experiment(request, state["evidence"], Hypothesis(**state["hypothesis"]))),
    )
    checkpoint("reviews", "independent-reviewers", lambda: independent_reviews(request, state))
    if not gate(state["reviews"]):
        failed = [
            f"{role}.{key}"
            for role, review in state["reviews"].items()
            for key, ok in review["checks"].items()
            if not ok
        ]
        checkpoint(
            "decision",
            "review-gate",
            lambda: asdict(DecisionRecord("rejected", "policy", "review-gate", ", ".join(failed))),
        )
    return state


def decide(store, ticket_id, outcome, reviewer, rationale):
    require(outcome in ("accepted", "rejected"), "invalid review outcome")
    require(
        0 < len(reviewer.strip()) <= 100 and 0 < len(rationale.strip()) <= 1000,
        "reviewer and rationale are required",
    )
    history = store.known(ticket_id)
    state = stages(history)
    record = asdict(DecisionRecord(outcome, "human", reviewer.strip(), rationale.strip()))
    if state.get("decision") == record:
        return state
    require(status(state) == "awaiting_human_review", "ticket is not awaiting human review")
    request = restore(state["ticket"])
    verified = independent_reviews(request, state)
    require(
        verified == state["reviews"] and gate(verified), "independent checks do not authorize a decision"
    )
    store.append(ticket_id, "decision", "human-review", record, history)
    return dict(state, decision=record)
