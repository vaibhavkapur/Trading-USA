import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from research.domain import ExperimentSpec, ResearchError, ResearchTicket
from research.store import Store


class JournalTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(Path(tmp.name) / "journal")
        self.addCleanup(self.store.db.close)
        self.ticket = ResearchTicket(
            "case", "Inspect sales growth", "2024-11-01T20:00:00Z", "2024-11-15T21:00:00Z", ExperimentSpec()
        )

    def test_retries_and_conflicting_writes(self):
        first = self.store.register(self.ticket)
        self.assertEqual(first, self.store.register(self.ticket))
        with self.assertRaises(ResearchError):
            self.store.append("case", "evidence", "agent", {}, [])
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.db.execute("DELETE FROM events")
        self.assertEqual(self.store.history("case"), [first])

    def test_invalid_spec(self):
        for args in [
            {"template": "../secret"},
            {"fee_bps": True},
            {"capital_cents": -1},
            {"allocation_bps": 10001},
        ]:
            with self.subTest(args=args), self.assertRaises(ResearchError):
                ExperimentSpec(**args)
