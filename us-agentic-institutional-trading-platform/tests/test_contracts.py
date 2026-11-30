import json
from jsonschema import Draft202012Validator
from desk.adapters import REGISTRY
from desk.common import HOME, MONOREPO
from desk.contracts import CONTRACTS, schema
from tests.base import DeskCase


class Contracts(DeskCase):
    def test_schema_matches_published_v1(self):
        exported = json.loads((HOME / "contracts/v1.json").read_text())
        self.assertEqual(exported, schema())
        Draft202012Validator.check_schema(exported)
        self.assertEqual(len(REGISTRY), 20)
        self.assertTrue(
            all(
                (MONOREPO / n / "plan.md").is_file() and v["interface_version"] == 1
                for n, v in REGISTRY.items()
            )
        )

    def test_native_and_host_contracts(self):
        o = self.step(self.submit(self.approved()))
        snap = self.desk.snapshot()
        for kind, record in [
            ("MarketEvent", snap["quote"][0]),
            ("TradeProposal", snap["proposal"][0]),
            ("Approval", snap["approval"][0]),
            ("RiskDecision", o["decision"]),
            ("ExecutionMandate", o),
            ("RouteDecision", snap["child"][0]),
            ("Fill", snap["fill"][0]),
            ("PortfolioSnapshot", snap["account"]),
            ("ExecutionCost", self.desk.tca(o["id"])),
            ("OrderEvent", self.desk.audit()[-1]),
        ]:
            with self.subTest(kind=kind):
                Draft202012Validator(CONTRACTS[kind]).validate(record)
