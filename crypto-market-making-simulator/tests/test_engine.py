import json
import os
import subprocess
import unittest
from decimal import Decimal as D
from pathlib import Path

from mm.analytics import Fill, PnLAttribution

ROOT = Path(__file__).resolve().parents[1]
BIN = Path(os.environ.get("MM_CORE", ROOT / "target" / "debug" / "mm-replay"))


def core(events, queue="conservative", latency=40, cap=4):
    data = f"v1 fixed {queue} 1 0 3 {cap} {latency}\n" + "\n".join(events) + "\n"
    out = subprocess.run([str(BIN)], input=data, text=True, capture_output=True, check=True)
    return [json.loads(s) for s in out.stdout.splitlines()]


class EngineTests(unittest.TestCase):
    def test_delayed_cancel_and_conservative_queue(self):
        events = [
            "0 book 99:2 101:2",
            "5 book 95:1 97:1",
            "10 trade B 99 2",
            "44 trade B 99 2",
            "45 trade B 99 3",
            "46 book 95:1 97:1",
        ]
        rows = core(events)
        fills = [r for r in rows if r["event"] == "fill"]
        self.assertEqual(
            [(r["ts_ms"], r["lots"], r["cancel_pending"]) for r in fills], [(44, 2, True)]
        )
        self.assertEqual(
            sum(r["lots"] for r in core(events, "optimistic") if r["event"] == "fill"), 3
        )
        self.assertFalse(any(r["event"] == "fill" for r in core(events, latency=0)))

    def test_late_trade_batch_cannot_fill_a_new_order(self):
        rows = core(["100 book 99:1 101:1", "110 trade B 99 5 98", "111 trade B 99 2 101"])
        self.assertEqual(
            [(r["ts_ms"], r["lots"]) for r in rows if r["event"] == "fill"], [(111, 1)]
        )

    def test_ledger_crosses_zero_and_reconciles(self):
        ledger = PnLAttribution()
        for side, price, qty in [("B", 100, 2), ("B", 105, 1), ("A", 110, 4)]:
            ledger.post(Fill(0, 1, side, price, qty, False), D(1), D(10))
        self.assertEqual(ledger.position, -1)
        self.assertEqual(ledger.realized, 25)
        self.assertEqual(ledger.mark(D(108), D(1)), (2, D("26.255")))
