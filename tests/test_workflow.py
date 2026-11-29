import tempfile
import unittest
from dataclasses import asdict, replace
from pathlib import Path
from unittest.mock import patch

from test_evidence import ticket

from research.domain import Hypothesis, ResearchError, RunManifest
from research.reviews import risk_review
from research.store import Store
from research.workflow import advance, decide, gate, stages, status


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(Path(tmp.name) / "journal.db")
        self.addCleanup(self.store.db.close)
        self.ticket = ticket()

    def start(self, request):
        self.store.register(request)
        return advance(self.store, request.ticket_id)

    def test_acceptance_requires_human_and_reproducible_metadata(self):
        state = self.start(self.ticket)
        key = self.ticket.ticket_id
        self.assertEqual(status(state), "awaiting_human_review")
        with self.assertRaises(ResearchError):
            decide(self.store, key, "accepted", "", "")
        result = decide(self.store, key, "accepted", "Test reviewer", "Verified the ledger.")
        self.assertEqual(status(result), "accepted")
        self.assertEqual(
            result, decide(self.store, key, "accepted", "Test reviewer", "Verified the ledger.")
        )
        self.assertEqual(self.start(self.ticket), result)
        for cite in result["hypothesis"]["citations"]:
            self.assertIn(cite, result["evidence"])
        self.assertEqual(result["run"]["spec"], asdict(self.ticket.spec))
        with self.assertRaises(ResearchError):
            decide(self.store, key, "rejected", "Bob", "Changed mind")

    def test_contradictory_reviews_reject(self):
        request = replace(self.ticket, spec=replace(self.ticket.spec, allocation_bps=7500))
        state = self.start(request)
        self.assertTrue(state["reviews"]["evaluation"]["checks"]["positive_net_pnl"])
        self.assertFalse(state["reviews"]["risk"]["checks"]["concentration"])
        self.assertFalse(gate(state["reviews"]))
        self.assertEqual(status(state), "rejected")
        with self.assertRaises(ResearchError):
            decide(self.store, request.ticket_id, "accepted", "Human", "Override")

    def test_recovery_uses_checkpoints(self):
        with patch("research.workflow.run_experiment", side_effect=ResearchError("timeout")):
            with self.assertRaises(ResearchError):
                self.start(self.ticket)
        history = self.store.history(self.ticket.ticket_id)
        self.assertEqual(history[-1]["payload"]["at_stage"], "run")
        self.assertNotIn("run", stages(history))
        with patch("research.workflow.retrieve", side_effect=AssertionError("duplicate retrieval")):
            self.assertEqual(status(advance(self.store, self.ticket.ticket_id)), "awaiting_human_review")

    def test_review_detects_tampering_and_risk_limits(self):
        state = self.start(self.ticket)
        run = RunManifest(**state["run"])
        h = Hypothesis(**state["hypothesis"])
        evidence = state["evidence"]

        def review(r):
            return risk_review(self.ticket, evidence, h, r).checks

        self.assertFalse(review(replace(run, seed=9))["reproducible_inputs"])
        self.assertFalse(review(replace(run, ledger=run.ledger[:-1]))["ledger"])
        rows = [dict(r, fees_cents=0) for r in run.ledger]
        self.assertFalse(review(replace(run, ledger=rows))["costs"])
        evidence[h.citations[0]]["available_at"] = "2025-01-01T00:00:00Z"
        self.assertFalse(review(run)["temporal_order"])
        self.assertFalse(review(run)["citations"])

    def test_missing_session_and_drawdown_are_independently_checked(self):
        from research.evidence import replay_dataset

        state = self.start(self.ticket)
        dataset, bars = replay_dataset(self.ticket)
        damaged = [dict(b) for b in bars[1:]]
        damaged[1]["close_cents"] = 100
        with patch("research.reviews.replay_dataset", return_value=(dataset, damaged)):
            review = risk_review(
                self.ticket,
                state["evidence"],
                Hypothesis(**state["hypothesis"]),
                RunManifest(**state["run"]),
            )
        self.assertFalse(review.checks["data_quality"])
        self.assertFalse(review.checks["drawdown"])
