"""The scripted operator approves one specific fixture order during this demo."""

from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from .desk import Desk
from .domain import ProposalRequest, ResearchRequest
from .tools import ReplayServer


def demo(path=None):
    with TemporaryDirectory() as tmp:
        target = Path(path) if path else Path(tmp) / "session.sqlite"
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            target.touch(mode=0o600, exist_ok=False)
        except FileExistsError:
            raise ValueError("demo_requires_new_database") from None
        server = ReplayServer()
        instant = datetime.fromisoformat(server.tape["clock"])
        desk = Desk(target, server, clock=lambda: instant)
        conv = "demo"
        request = ResearchRequest(conversation=conv, text="Research AAPL")
        research = desk.research(request)

        def propose(key, text):
            return desk.propose(
                ProposalRequest(conversation=conv, request_id=key, text=text)
            )

        small = propose("first", "Buy 2 shares of AAPL at 100.00")
        key = small["proposal_hash"]
        approval = desk.approve(conv, key)
        receipt = desk.submit(conv, key)
        confirmed = desk.reconcile(conv, key)
        oversized = propose("oversized", "Buy 51 shares of AAPL at 100.00")
        return {
            "version": 1,
            "source": server.tape["source"],
            "research": research,
            "proposal": small,
            "approval": approval.model_dump(mode="json"),
            "execution": receipt.model_dump(mode="json"),
            "reconciliation": confirmed.status,
            "blocked": oversized["risk"],
            "trace": [r["kind"] for r in desk.store.history(conv)],
        }
