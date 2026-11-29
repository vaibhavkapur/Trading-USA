import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_book import event, header
from test_engine import BIN, core

from mm.analytics import analyze
from mm.book import Session, load_tape
from mm.capture import capture
from mm.replay import DEFAULTS, FIXTURES, ROOT, settings


class WorkflowTests(unittest.TestCase):
    def cli(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "mm.replay", "--core", str(BIN), *args],
            text=True,
            capture_output=True,
        )

    def test_offline_golden_report_and_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "out"
            run = self.cli("--out", str(dest), "--json")
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(
                json.loads(run.stdout), json.loads((ROOT / "fixtures/expected.json").read_text())
            )
            self.assertEqual(
                json.loads(run.stdout), json.loads((dest / "summary.json").read_text())
            )
            fills = [
                json.loads(s)
                for s in (dest / "session-2/skew-conservative/fills.jsonl").read_text().splitlines()
            ]
            self.assertTrue(
                any(f["cancel_pending"] and f["markout_usd"].startswith("-") for f in fills)
            )
            self.assertTrue(all(abs(f["position_lots"]) <= 6 for f in fills))
            self.assertNotEqual(self.cli("--out", str(dest)).returncode, 0)

    def test_invalid_run_leaves_no_partial_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "out"
            bad = Path(tmp) / "bad.jsonl"
            bad.write_text(json.dumps(header()) + "\n{}\n")
            run = self.cli("--out", str(dest), str(FIXTURES[0]), str(bad))
            self.assertNotEqual(run.returncode, 0)
            self.assertIn("replay_failed", run.stderr)
            self.assertFalse(dest.exists())

    def test_markout_censors_gaps_and_end_of_tape(self):
        events = [
            "0 book 99:1 101:1",
            "5 trade B 99 4",
            "10 reset disconnect",
            "120 book 89:1 91:1",
            "130 trade A 91 4",
        ]
        cfg = dict(settings(DEFAULTS), markout_ms=50)
        stats, fills = analyze(core(events), Session.parse(header()), cfg, 131)
        self.assertEqual(stats["marked_fills"], 0)
        self.assertTrue(all(r["markout_usd"] is None for r in fills))

    def test_capture_reconnects_and_tape_replays(self):
        class Socket:
            def __init__(self, rows):
                self.rows = iter(rows)
                self.sent = []

            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def send(self, raw):
                self.sent.append(json.loads(raw))

            def recv(self, timeout):
                try:
                    return json.dumps(next(self.rows)["frame"])
                except StopIteration:
                    clock[0] = 3
                    raise TimeoutError from None

        clock = [0]
        first = Socket([event(0, 0, True), event(1, 2)])
        second = Socket([event(2, 0, True)])
        sockets = iter([first, second])
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("mm.capture.time.monotonic", side_effect=lambda: clock[0]),
            patch("mm.capture.time.sleep"),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            path = Path(tmp) / "capture.jsonl"
            capture("coinbase", path, 2, connect=lambda *a, **kw: next(sockets))
            _, wire = load_tape(path, 2000)
            self.assertEqual(sum(" book " in line for line in wire), 2)
            self.assertTrue(any("sequence_gap" in line for line in wire))
            self.assertEqual(first.sent, second.sent)

    @unittest.skipUnless(importlib.util.find_spec("pyarrow"), "optional Parquet dependency absent")
    def test_parquet_matches_fill_journal(self):
        import pyarrow.parquet as pq

        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "out"
            run = self.cli(
                "--out",
                str(dest),
                "--parquet",
                "--policy",
                "fixed",
                "--queue",
                "conservative",
                str(FIXTURES[0]),
            )
            self.assertEqual(run.returncode, 0, run.stderr)
            case = dest / "session-1/fixed-conservative"
            table = pq.read_table(case / "fills.parquet")
            self.assertEqual(table.schema.metadata[b"simulated"], b"true")
            rows = [json.loads(s) for s in (case / "fills.jsonl").read_text().splitlines()]
            self.assertEqual(
                table.to_pylist(), [{k: r[k] for k in table.column_names} for r in rows]
            )

    @unittest.skipUnless(
        os.environ.get("MM_PUBLIC_SMOKE") == "1", "opt-in public WebSocket capture disabled"
    )
    def test_public_capture(self):
        for venue in ("coinbase", "kraken"):
            with self.subTest(venue=venue), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "tape.jsonl"
                capture(venue, path, 10)
                load_tape(path, 2000)

    def test_kraken_wire_capture_to_fifo_ledger(self):
        import zlib

        book = dict(
            channel="book",
            type="snapshot",
            data=[
                dict(
                    symbol="BTC/USD",
                    bids=[dict(price=98, qty=1)],
                    asks=[dict(price=102, qty=1)],
                    checksum=zlib.crc32(b"1021981"),
                )
            ],
        )
        trade = dict(
            channel="trade",
            type="update",
            data=[
                dict(
                    symbol="BTC/USD",
                    side="sell",
                    price=98,
                    qty=4,
                    timestamp="1970-01-01T00:00:01.015123456Z",
                    trade_id=1,
                )
            ],
        )
        records = [
            dict(header("kraken"), source="public_capture"),
            dict(ts_ms=1000, frame=json.dumps(book)),
            dict(ts_ms=1020, frame=json.dumps(trade)),
            dict(ts_ms=1220, frame=json.dumps(dict(channel="heartbeat"))),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tape.jsonl"
            path.write_text("".join(json.dumps(r) + "\n" for r in records))
            run = self.cli("--json", "--policy", "fixed", "--queue", "conservative", str(path))
            self.assertEqual(run.returncode, 0, run.stderr)
            result = json.loads(run.stdout)["sessions"][0]["runs"][0]
            self.assertEqual(
                (
                    result["final_lots"],
                    result["unrealized_usd"],
                    result["fees_usd"],
                    result["net_usd"],
                    result["markout_usd"],
                ),
                (3, "6", "0.0147", "5.9853", "6"),
            )
