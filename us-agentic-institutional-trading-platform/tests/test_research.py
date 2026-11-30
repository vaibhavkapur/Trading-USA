from unittest.mock import patch
from desk.common import DeskError
from desk.research import PROMPT, finish
from tests.base import DeskCase


class Research(DeskCase):
    def test_repeatability_and_proposal_boundary(self):
        def work(key):
            t = self.desk.command("proposer", "research", {"prompt": PROMPT}, key)
            result = finish(self.desk, t["id"])
            self.assertEqual(result["status"], "completed", result)
            return result["run_id"]

        rid = work("first")
        self.assertEqual(work("second"), rid)
        run = self.desk.snapshot()["run"][0]
        self.assertEqual(run["pair"], ["ALFA", "BRAV"])
        self.assertEqual(run["holdout"]["net_pnl_cents"], 8819)
        self.assertEqual(self.desk.snapshot()["order"], [])
        with self.assertRaisesRegex(DeskError, "RESEARCH_ORDER_MISMATCH"):
            self.cmd(
                "proposer",
                "propose",
                run_id=rid,
                orders=[dict(run["orders"][0], quantity=1)],
            )
        self.cmd("proposer", "propose", run_id=rid, orders=run["orders"])
        self.assertEqual(self.desk.snapshot()["order"], [])

    def test_failed_worker_is_visible(self):
        t = self.cmd("researcher", "research", prompt=PROMPT)
        with patch(
            "desk.research.execute", side_effect=DeskError("PROVIDER_UNAVAILABLE")
        ):
            result = finish(self.desk, t["id"])
        self.assertEqual(result["status"], "failed")
        self.assertEqual(self.desk.snapshot()["proposal"], [])
