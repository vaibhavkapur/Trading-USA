from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from desk.service import Desk


class DeskCase(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.desk = Desk(self.root / "session")
        self.i = 0

    def cmd(self, role, action, **data):
        self.i += 1
        return self.desk.command(role, action, data, f"test-{self.i}")

    def propose(self, n=15, side="buy", symbol="ALFA", limit=10003, **opts):
        orders = [
            dict(
                symbol=symbol,
                side=side,
                quantity=n,
                limit_cents=limit,
                algorithm="TWAP",
            )
        ]
        return self.cmd("proposer", "propose", orders=orders, **opts)

    def approved(self, **opts):
        p = self.propose(**opts)
        self.cmd(
            "approver", "approve", proposal_id=p["id"], proposal_hash=p["proposal_hash"]
        )
        return p

    def submit(self, p):
        return self.cmd(
            "operator", "submit", approval_id=p["id"], proposal_hash=p["proposal_hash"]
        )["orders"][0]

    def step(self, o, **opts):
        self.cmd("operator", "prepare", order_id=o["id"])
        return self.cmd("operator", "deliver", order_id=o["id"], **opts)
