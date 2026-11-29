import unittest
from pathlib import Path

from earnings.domain import DataError, Quarter, utc
from earnings.feed import read_feed

ROOT = Path(__file__).resolve().parents[1]


class HistoryTests(unittest.TestCase):
    def test_fiscal_calendar_and_amendment(self):
        feed = read_feed(ROOT / "fixtures/replay")
        event = feed.events[3]
        self.assertEqual(event.period, Quarter(2025, 2))
        self.assertEqual(feed.events[4].amends, event.id)
        self.assertLess(event.filed_at, feed.events[4].filed_at)

    def test_quarter_offsets(self):
        for year in range(2000, 2030):
            for q in range(1, 5):
                period = Quarter(year, q)
                self.assertEqual(period.back(4), Quarter(year - 1, q))
                self.assertEqual(period.back(1).back(3), period.back(4))

    def test_naive_time_is_rejected(self):
        with self.assertRaises(DataError):
            utc("2025-02-01")

    def test_invalid_history_rejected(self):
        import json
        import tempfile

        manifest = json.loads((ROOT / "fixtures/replay/manifest.json").read_text())
        for change in [
            {"amends": "unknown-parent"},
            {"file": "../elsewhere.html"},
            {"filed_at": "2024-11-05T21:05:00Z"},
            {"period_end": "2024-05-31"},
        ]:
            with self.subTest(change=change), tempfile.TemporaryDirectory() as tmp:
                filings = list(manifest["filings"])
                filings[4] = {**filings[4], **change}
                (Path(tmp) / "manifest.json").write_text(
                    json.dumps({**manifest, "filings": filings})
                )
                with self.assertRaises(DataError):
                    read_feed(Path(tmp))
