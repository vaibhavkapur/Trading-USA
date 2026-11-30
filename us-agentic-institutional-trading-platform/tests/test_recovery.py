import random
from unittest.mock import patch
from desk.cli import backup
from desk.common import DeskError
from desk.service import Command, Desk
from tests.base import DeskCase


class Recovery(DeskCase):
    def test_disconnect_cancel_late_fill_and_replay(self):
        o = self.step(self.submit(self.approved()), fault="disconnect")
        self.assertEqual(o["state"], "UNKNOWN")
        self.assertEqual(self.desk.reconcile()["status"], "hold")
        self.cmd("operator", "switch", enabled=True)
        self.desk = Desk(self.root / "session")
        self.assertEqual(
            self.cmd("operator", "recover", order_id=o["id"])["state"], "CANCEL_PENDING"
        )
        self.cmd("operator", "confirm_cancel", order_id=o["id"])
        for _ in range(3):
            self.cmd("operator", "recover", order_id=o["id"])
        s = self.desk.snapshot()
        self.assertEqual(
            (
                len(s["fill"]),
                s["order"][0]["filled"],
                s["account"]["positions"]["ALFA"],
            ),
            (1, 5, 5),
        )
        self.assertEqual(self.desk.reconcile()["breaks"], [])

    def test_crash_after_venue_commit_blocks_conflicts(self):
        o = self.submit(self.approved())
        self.cmd("operator", "prepare", order_id=o["id"])
        with patch.object(Command, "apply", side_effect=RuntimeError("injected crash")):
            with self.assertRaises(RuntimeError):
                self.cmd("operator", "deliver", order_id=o["id"])
        self.desk = Desk(self.root / "session")
        blocked = self.submit(self.approved())
        self.assertIn("RECONCILIATION_HOLD", blocked["decision"]["reason_codes"])
        self.cmd("operator", "deliver", order_id=o["id"])
        self.assertEqual(self.desk.reconcile()["breaks"], [])
        self.assertEqual(len(self.desk.snapshot()["fill"]), 1)

    def test_transaction_rollback_at_dispatch_intent(self):
        o = self.submit(self.approved())
        save = Command.save

        def fail(c, k, i, r, n):
            out = save(c, k, i, r, n)
            if n == "dispatch.intent":
                raise RuntimeError("crash")
            return out

        with patch.object(Command, "save", fail):
            with self.assertRaises(RuntimeError):
                self.cmd("operator", "prepare", order_id=o["id"])
        self.assertEqual(self.desk.snapshot()["child"], [])
        self.assertEqual(self.step(o)["filled"], 5)

    def test_reject_backup_and_journal_tamper(self):
        o = self.step(self.submit(self.approved()), fault="reject")
        self.assertEqual(o["state"], "REJECTED")
        self.assertEqual(backup(self.desk, self.root / "copy"), self.desk.reconcile())
        with self.desk.tx() as db:
            db.execute("UPDATE journal SET hash='broken' WHERE seq=1")
        with self.assertRaisesRegex(DeskError, "JOURNAL_DIVERGENCE"):
            self.desk.replay()

    def test_generated_partial_fill_and_cancel_conservation(self):
        rng = random.Random(71203)
        for i in range(12):
            n = rng.randint(1, 16)
            o = self.submit(self.approved(n=n))
            o = self.step(o)
            if o["filled"] < n:
                self.cmd("operator", "cancel", order_id=o["id"])
                o = self.cmd("operator", "confirm_cancel", order_id=o["id"])
            self.assertLessEqual(o["filled"], n)
            self.assertEqual(self.desk.reconcile()["status"], "matched")
            self.cmd("operator", "advance", milliseconds=1001)

    def test_sell_cost_sign(self):
        b = self.submit(self.approved(n=1))
        self.step(b)
        s = self.submit(self.approved(n=1, side="sell", limit=10001))
        self.step(s)
        for o in (b, s):
            self.assertEqual(self.desk.tca(o["id"])["cost_x2_cents"], 4)

    def test_linked_replace_requires_new_exact_approval(self):
        o = self.step(self.submit(self.approved()))
        self.cmd("operator", "cancel", order_id=o["id"])
        with self.assertRaisesRegex(DeskError, "INVALID_REPLACEMENT"):
            self.propose(n=5, replaces=o["id"])
        self.cmd("operator", "confirm_cancel", order_id=o["id"])
        p = self.approved(n=5, replaces=o["id"])
        self.assertEqual(self.submit(p)["replaces"], o["id"])
        with self.assertRaisesRegex(DeskError, "ALREADY_REPLACED"):
            self.submit(self.approved(n=5, replaces=o["id"]))

    def test_price_correction_after_terminal_and_crash(self):
        from desk.common import digest

        o = self.step(self.submit(self.approved(n=1)))
        fill = self.desk.snapshot()["fill"][0]
        args = dict(
            order_id=o["id"],
            fill_id=fill["id"],
            expected_hash=digest(fill),
            price_cents=10001,
            fee_cents=0,
        )
        with patch.object(
            Command, "apply_corrections", side_effect=RuntimeError("crash")
        ):
            with self.assertRaises(RuntimeError):
                self.cmd("operator", "correct", **args)
        self.assertEqual(self.desk.reconcile()["status"], "hold")
        self.desk = Desk(self.root / "session")
        for _ in range(2):
            self.cmd("operator", "recover", order_id=o["id"])
        self.assertEqual(self.desk.reconcile()["status"], "matched")
        self.assertEqual(
            self.desk.snapshot()["account"]["cash_cents"], 10000000 - 10001
        )
        self.assertEqual(self.desk.tca(o["id"])["cost_x2_cents"], -2)
