import csv
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from microstructure.databento import fetch
from microstructure.domain import DataError, read_dataset


class AdapterTest(unittest.TestCase):
    @patch.dict("os.environ", {"DATABENTO_API_KEY": "test"})
    def test_budget_and_decode(self):
        calls = []

        def transport(endpoint, params, key):
            calls.append((endpoint, params))
            if endpoint == "metadata.get_cost":
                return b"0.05"
            stream = io.StringIO()
            writer = csv.writer(stream)
            writer.writerow(
                [
                    "publisher_id",
                    "instrument_id",
                    "sequence",
                    "ts_event",
                    "ts_recv",
                    "action",
                    "flags",
                    "price",
                    "size",
                    "side",
                    "bid_px_00",
                    "ask_px_00",
                    "bid_sz_00",
                    "ask_sz_00",
                ]
            )
            writer.writerow(
                [
                    2,
                    100,
                    55,
                    1747056600000000000,
                    1747056600000000001,
                    "T",
                    128,
                    100,
                    5,
                    "B",
                    99,
                    101,
                    3,
                    4,
                ]
            )
            return stream.getvalue().encode()

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "licensed"
            args = ("AAA", "2025-05-12T13:30:00+00:00", "2025-05-12T13:31:00+00:00")
            with self.assertRaises(DataError):
                fetch(*args, "0", path, transport)
            self.assertEqual(len(calls), 1)
            self.assertFalse(path.exists())
            fetch(*args, "0.05", path, transport)
            manifest, events = read_dataset(path)
            self.assertEqual([e.kind for e in events], ["quote", "trade"])
            self.assertEqual(events[1].payload.side, "buy")
            self.assertEqual(events[0].source_sequence, 55)
            self.assertEqual(manifest.sequence_policy, "observed")
            self.assertEqual(calls[-2][1], {k: calls[-1][1][k] for k in calls[-2][1]})
