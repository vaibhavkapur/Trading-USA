"""Offline audit bundles and a read-only dashboard rendered from the journal."""

import json
import os
import tempfile
from dataclasses import asdict
from html import escape
from importlib import resources
from pathlib import Path

from .domain import AgentTrace, DecisionRecord, Hypothesis, canonical, digest, require
from .evidence import PINS, asset, propose, retrieve
from .experiment import run_experiment
from .workflow import gate, independent_reviews, restore, stages, status


def publish(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf8", dir=path.parent, delete=False) as handle:
        tmp = Path(handle.name)
        try:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    return path


def export_audit(store, ticket_id, root):
    history = store.known(ticket_id)
    bundle = {
        "schema_version": 1,
        "ticket": ticket_id,
        "head": history[-1]["hash"],
        "events": history,
        "sources": {
            name: {"file_sha256": checksum, "data": asset(name)} for name, checksum in PINS.items()
        },
    }
    path = root / "exports" / ticket_id / (bundle["head"] + ".json")
    return publish(path, json.dumps(bundle, ensure_ascii=False, indent=2) + "\n")


def verify_bundle(bundle):
    """Verify the chain and regenerate the completed stages from shipped inputs."""
    events = bundle["events"]
    require(
        bundle["schema_version"] == 1 and events and bundle["head"] == events[-1]["hash"],
        "invalid audit head",
    )
    expected_sources = {name: {"file_sha256": value, "data": asset(name)} for name, value in PINS.items()}
    require(bundle["sources"] == expected_sources, "audit sources differ from release")
    previous = None
    expected = iter(("ticket", "evidence", "hypothesis", "run", "reviews", "decision"))
    for seq, event in enumerate(events, 1):
        body = {k: v for k, v in event.items() if k != "hash"}
        stage, payload = event["stage"], event["payload"]
        require(
            event["schema_version"] == 1
            and event["ticket"] == bundle["ticket"]
            and seq == event["seq"]
            and previous == event["previous"]
            and digest(body) == event["hash"],
            "broken event chain",
        )
        trace = AgentTrace(**event["trace"])
        require(
            trace.stage == stage
            and trace.inputs == ([previous] if previous else [])
            and trace.output_sha256 == digest(payload),
            "invalid trace",
        )
        if stage != "failure":
            require(stage == next(expected, None), "invalid stage order")
        previous = event["hash"]
    state = stages(events)
    request = restore(state["ticket"])
    require(request.ticket_id == bundle["ticket"], "ticket mismatch")
    if "evidence" in state:
        require(state["evidence"] == retrieve(request), "evidence mismatch")
    if "hypothesis" in state:
        require(state["hypothesis"] == asdict(propose(state["evidence"])), "hypothesis mismatch")
    if "run" in state:
        rerun = run_experiment(request, state["evidence"], Hypothesis(**state["hypothesis"]))
        require(state["run"] == asdict(rerun), "run replay mismatch")
    if "reviews" in state:
        require(state["reviews"] == independent_reviews(request, state), "review mismatch")
    if "decision" in state:
        decision = DecisionRecord(**state["decision"])
        allowed = gate(state["reviews"])
        require(
            decision.outcome in ("accepted", "rejected")
            and decision.reviewer.strip()
            and decision.rationale.strip()
            and (
                decision.authority == "human"
                if allowed
                else (decision.authority == "policy" and decision.outcome == "rejected")
            ),
            "decision gate mismatch",
        )
    return {
        "ticket": request.ticket_id,
        "status": status(state),
        "events": len(events),
        "verified_head": previous,
    }


def usd(cents):
    sign = "−" if cents < 0 else ""
    return f"{sign}${abs(cents) // 100:,}.{abs(cents) % 100:02}"


def e(value):
    return escape(str(value), quote=True)


def label(value):
    return e(value.replace("_", " ").capitalize())


def ticket_section(state, events):
    ticket = state["ticket"]
    sections = []
    if "hypothesis" in state:
        sections.append(f"<p>{e(state['hypothesis']['statement'])}</p>")
    for citation, evidence in state.get("evidence", {}).items():
        source = e(evidence["source"])
        link = (
            f'<a href="{source}">SEC filing ↗</a>' if source.startswith("https://www.sec.gov/") else source
        )
        sections.append(
            f"<details><summary>{label(evidence['kind'])} · {e(evidence['locator'])}</summary>"
            f"<p>{link} · Available {e(evidence['available_at'])}</p><p>{e(evidence['quoted_text'])}</p>"
            f"<code>{e(canonical(evidence['facts']))}</code><p>{e(evidence['entitlement'])}</p><code>{e(citation)}</code></details>"
        )
    if "run" in state:
        rows = "".join(
            f"<tr><td>{e(r['session'])}</td><td>{r['shares']}</td><td>{usd(r['fees_cents'])}</td>"
            f"<td>{usd(r['cash_cents'])}</td><td>{usd(r['equity_cents'])}</td></tr>"
            for r in state["run"]["ledger"]
        )
        sections.append(
            "<details><summary>Replay ledger</summary><div class=scroll><table><tr><th>Session</th><th>Shares at close</th>"
            f"<th>Fees</th><th>Cash</th><th>Equity</th></tr>{rows}</table></div></details>"
        )
    for role, review in state.get("reviews", {}).items():
        checks = "".join(
            f"<li>{label(name)} <b class={'pass' if ok else 'fail'}>{'Pass' if ok else 'Fail'}</b></li>"
            for name, ok in review["checks"].items()
        )
        metrics = review["measurements"]
        if role == "risk":
            limits = metrics["policy"]
            detail = (
                f"Peak concentration {metrics['peak_concentration_bps'] / 100:.2f}% (limit {limits['max_concentration_bps'] / 100:g}%). "
                f"Maximum drawdown {metrics['max_drawdown_bps'] / 100:.2f}% (limit {limits['max_drawdown_bps'] / 100:g}%). "
                f"Total fees {usd(metrics['total_fees_cents'])}."
            )
        else:
            detail = f"Realized P&amp;L {usd(metrics['net_pnl_cents'])} against a cash benchmark of {usd(metrics['benchmark_pnl_cents'])}."
        sections.append(
            f"<details><summary>{label(role)} review · {e(review['reviewer'])}</summary><p>{detail}</p><ul>{checks}</ul></details>"
        )
    trace = "".join(
        f"<li>{e(v['stage'])} · {e(v['trace']['agent'])}<small>{e(v['recorded_at'])}</small>"
        + (f"<small>{e(v['payload']['message'])}</small>" if v["stage"] == "failure" else "")
        + "</li>"
        for v in events
    )
    sections.append(
        f"<details><summary>Agent trace · {len(events)} events</summary><ol>{trace}</ol></details>"
    )
    if "decision" in state:
        d = state["decision"]
        sections.append(f"<p><b>{label(d['outcome'])}</b> · {e(d['reviewer'])} · {e(d['rationale'])}</p>")
    return (
        f"<article id='{e(ticket['ticket_id'])}'><h2>{e(ticket['ticket_id'])}</h2><p>{e(ticket['brief'])}</p>"
        f"<small>Research cutoff {e(ticket['as_of'])} · Replay through {e(ticket['evaluate_through'])}</small>{''.join(sections)}</article>"
    )


def dashboard(store, root):
    summaries, cards = [], []
    for key in store.tickets():
        history = store.known(key)
        state = stages(history)
        spec = state["ticket"]["spec"]
        run = state.get("run")
        risk = state.get("reviews", {}).get("risk", {}).get("measurements", {})
        pnl = usd(run["net_pnl_cents"]) if run else "—"
        drawdown = f"{risk['max_drawdown_bps'] / 100:.2f}%" if risk else "—"
        condition = "stage_failed" if history[-1]["stage"] == "failure" else status(state)
        summaries.append(
            f"<tr><td><a href='#{e(key)}'>{e(key)}</a></td><td>{spec['allocation_bps'] / 100:g}%</td>"
            f"<td>{pnl}</td><td>{drawdown}</td><td>{label(condition)}</td></tr>"
        )
        card = ticket_section(state, history)
        bundle = Path("exports") / key / (history[-1]["hash"] + ".json")
        if (root / bundle).is_file():
            card = card.replace(
                "</article>",
                f'<p><a href="{e(bundle.as_posix())}" download>Download audit JSON</a></p></article>',
            )
        cards.append(card)
    template = resources.files("research.assets").joinpath("dashboard.html").read_text(encoding="utf8")
    empty = "<tr><td colspan=5>No tickets registered.</td></tr>"
    html = template.replace("<!-- rows -->", "".join(summaries) or empty).replace(
        "<!-- cards -->", "".join(cards)
    )
    return publish(root / "dashboard.html", html)
