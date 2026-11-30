from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from desk.adapters import execute
from desk.common import DeskError
from desk.scenarios import replay_demo


class Interfaces(unittest.TestCase):
    def test_gap_from_native_itch_stops_route(self):
        self.assertEqual(replay_demo(None)["venue_submits"], 0)

    def test_changed_native_record_rejected(self):
        with (
            TemporaryDirectory() as temp,
            patch("desk.adapters.worker", return_value='{"unrelated": 1}'),
        ):
            with self.assertRaisesRegex(DeskError, "CONTRACT_MISMATCH"):
                execute("options-strategy-engine", Path(temp))
