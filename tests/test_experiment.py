import os
import subprocess
import sys
import unittest
from dataclasses import replace
from unittest.mock import patch

from test_evidence import ticket

from research.domain import ResearchError
from research.evidence import propose, retrieve
from research.experiment import run_experiment, worker_source


class ExperimentTests(unittest.TestCase):
    def setUp(self):
        self.ticket = ticket()
        self.evidence = retrieve(self.ticket)
        self.hypothesis = propose(self.evidence)

    def run_case(self, request):
        return run_experiment(request, self.evidence, self.hypothesis)

    def test_deterministic_and_self_financing(self):
        run = self.run_case(self.ticket)
        self.assertEqual(run, self.run_case(self.ticket))
        self.assertEqual(run.net_pnl_cents, 15099)
        for allocation in (1, 100, 2500, 9900):
            for fee in (0, 10, 100):
                spec = replace(self.ticket.spec, allocation_bps=allocation, fee_bps=fee)
                result = self.run_case(replace(self.ticket, spec=spec))
                self.assertTrue(all(row["cash_cents"] >= 0 for row in result.ledger))
                self.assertEqual(result.ledger[-1]["shares"], 0)

    def test_worker_timeout_is_observable(self):
        with patch(
            "research.experiment.subprocess.run", side_effect=subprocess.TimeoutExpired("worker", 4)
        ):
            with self.assertRaisesRegex(ResearchError, "TimeoutExpired"):
                self.run_case(self.ticket)

    def test_worker_capabilities(self):
        # Exercise the actual hook after the same trusted imports as worker startup.
        for expression in ["open('/etc/passwd')", "socket.socket()", "os.system('true')"]:
            program = (
                "import os, socket\n" + worker_source().decode().split('if __name__ == "__main__":')[0]
            )
            program += "\nsys.addaudithook(restrict)\n" + expression
            proc = subprocess.run([sys.executable, "-I", "-S", "-c", program], capture_output=True, env={})
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn(b"worker capability denied", proc.stderr)

    def test_parent_secrets_are_omitted(self):
        real_run = subprocess.run
        with (
            patch.dict(os.environ, {"RESEARCH_TEST_SECRET": "sentinel"}),
            patch("research.experiment.subprocess.run", wraps=real_run) as launch,
        ):
            self.run_case(self.ticket)
            self.assertEqual(launch.call_args.kwargs["env"], {})
