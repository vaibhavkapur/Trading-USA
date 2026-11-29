"""End-to-end tests, runnable with unittest or pytest, no third-party imports."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from demo import POLICIES, build, replay
from generate import generate


class OfflineWorkflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.binary = build()
        cls.config = ROOT / "config/venues.sor"

    def test_golden_tapes_and_policies(self):
        expected = json.loads((ROOT / "fixtures/expected.json").read_text())
        for case, policies in expected.items():
            tape = ROOT / f"fixtures/{case}.sor"
            self.assertEqual(generate(42, case).encode(), tape.read_bytes())
            for policy in POLICIES:
                with self.subTest(case=case, policy=policy):
                    cmd = [str(self.binary), str(self.config), str(tape), policy]
                    raw = subprocess.check_output(cmd)
                    self.assertEqual(raw, subprocess.check_output(cmd))
                    log = [json.loads(line) for line in raw.splitlines()]
                    self.assertEqual(log[-1], policies[policy]["metrics"])
                    self.assertEqual(hashlib.sha256(raw).hexdigest(), policies[policy]["trace_sha256"])
                    self.check_ledger(log)

    def check_ledger(self, rows):
        # Independently reconstruct shares, cash, book and active children from the wire log.
        start = rows[0]
        side = start["side"]
        sign = 1 if side == "buy" else -1
        touch = "ask" if side == "buy" else "bid"
        parent = start["quantity"]
        epoch = last_time = start["utc_ms"]
        open_orders, quotes, policies, online = {}, {}, {}, {}
        seen = set()
        filled = fees = notional = 0
        for row in rows:
            event, now = row["event"], row["utc_ms"]
            self.assertEqual(row["v"], 1)
            self.assertGreaterEqual(now, last_time)
            last_time = now
            name = row.get("venue")
            if event == "venue_policy":
                policies[name] = row
                online[name] = True
            elif event == "status":
                if online[name] != row["online"]:
                    quotes.pop(name, None)
                online[name] = row["online"]
            elif event == "quote" and online[name]:
                quotes[name] = [now, row[touch], row[touch + "_size"]]
            elif event in ("submit", "fill"):
                qty, child = row["quantity"], row["child"]
                when, price, size = quotes[name]
                self.assertTrue(online[name])
                self.assertLessEqual(now - when, start["max_age_ms"])
                self.assertLessEqual(qty, size)
                self.assertGreater(qty, 0)
                self.assertLessEqual(sign * price, sign * start["limit"])
                for venue, (ts, protected_price, capacity) in quotes.items():
                    if (policies[venue]["protected"] and online[venue] and capacity > 0
                            and now - ts <= start["max_age_ms"]):
                        self.assertLessEqual(sign * price, sign * protected_price)
                if event == "submit":
                    self.assertLess(now - epoch, start["deadline_ms"])
                    self.assertLessEqual(qty, policies[name]["clip"])
                    self.assertNotIn(child, seen)
                    self.assertNotIn(name, [c[0] for c in open_orders.values()])
                    self.assertEqual(price, row["limit"])
                    seen.add(child)
                    open_orders[child] = [name, qty, price]
                else:
                    order = open_orders[child]
                    self.assertEqual(name, order[0])
                    self.assertLessEqual(qty, order[1])
                    self.assertLessEqual(sign * price, sign * order[2])
                    self.assertEqual(price, row["price"])
                    self.assertEqual(row["fee_per_share"], policies[name]["fee_per_share"])
                    filled += qty
                    fees += qty * row["fee_per_share"]
                    notional += qty * price
                    quotes[name][2] -= qty
                    order[1] -= qty
                    if order[1] == 0:
                        del open_orders[child]
            elif event in ("ioc_cancel", "cancel_ack", "reject"):
                venue, left, _ = open_orders.pop(row["child"])
                self.assertEqual((name, row["quantity"]), (venue, left))
            elif event == "balance":
                reserved = sum(c[1] for c in open_orders.values())
                self.assertEqual((row["filled"], row["reserved"]), (filled, reserved))
                self.assertEqual(row["free"], parent - reserved - filled)
            self.assertLessEqual(filled + sum(c[1] for c in open_orders.values()), parent)
        self.assertFalse(open_orders)
        m = rows[-1]
        self.assertEqual((m["event"], m["filled"], m["unfilled"], m["fees"], m["notional"]),
                         ("metrics", filled, parent - filled, fees, notional))
        self.assertEqual(m["children"], len(seen))
        self.assertEqual(m["fill_rate_ppm"], filled * 1_000_000 // parent)
        mid = m["arrival_mid_x2"]
        self.assertEqual(m["effective_cost_x2"], None if mid is None else
                         sign * (2 * notional - filled * mid) + 2 * fees)

    def test_generated_adverse_replays(self):
        with tempfile.TemporaryDirectory() as directory:
            tape = Path(directory) / "stress.sor"
            cfg = Path(directory) / "venues.sor"
            for seed in range(32):
                # Vary latency and expiry independently of tape events.
                cfg.write_text(self.config.read_text().replace(
                    "controls 20 8", f"controls {1 + seed % 9} {1 + seed % 6}"))
                tape.write_text(generate(seed, "stress"))
                for policy in POLICIES:
                    with self.subTest(seed=seed, policy=policy):
                        self.check_ledger(replay(self.binary, cfg, tape, policy))

    def test_unavailable_benchmark_and_invalid_input(self):
        with tempfile.TemporaryDirectory() as directory:
            tape = Path(directory) / "late.sor"
            tape.write_text(generate(42, "demo").replace("quote 0", "quote 1"))
            rows = replay(self.binary, self.config, tape, "cost")
            self.assertEqual(rows[-1]["filled"], 1000)
            self.assertIsNone(rows[-1]["effective_cost_x2"])
            tape.write_text(tape.read_text() + "status 2 UNKNOWN down\n")
            result = subprocess.run([str(self.binary), str(self.config), str(tape), "cost"],
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(result.stdout)
            self.assertIn("unknown venue", result.stderr)


if __name__ == "__main__":
    unittest.main()
