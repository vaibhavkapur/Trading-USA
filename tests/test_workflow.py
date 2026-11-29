import json
from pathlib import Path

from portfolio_manager.cli import main
from portfolio_manager.desk import Approval, PaperDesk
from portfolio_manager.domain import D
from portfolio_manager.evaluation import comparison

ROOT = Path(__file__).resolve().parents[1]
AT = "2025-03-28T17:00:00+00:00"


def test_golden_offline_replay(case, tmp_path):
    policy, market = case
    desk = PaperDesk(tmp_path / "replay.db", policy, market)
    snap, p = desk.propose("minimum_variance", AT)
    results = comparison(policy, market, snap, p)
    expected = json.loads((ROOT / "fixtures/expected.json").read_text())
    for method, row in results.items():
        proposal = row["proposal"]
        actual = {s: f"{w:.6f}" for s, w in proposal.target.weights.items()}
        assert actual == expected[method]["weights"]
        assert str(proposal.projection.total_fees) == expected[method]["fees"]
        actual_scenarios = [
            [f"{x[k]:.6f}" for k in ("gross", "net")] for x in row["scenarios"]
        ]
        assert actual_scenarios == expected[method]["gross_net_windows"]
        for result in row["scenarios"]:
            assert abs(
                result["gross"]
                - result["net"]
                - proposal.projection.total_fees / snap.nav
            ) < D("1e-25")
    r = desk.execute(Approval(p.proposal_hash, "test-reviewer", AT), lambda: AT)
    assert r["post_trade"]["positions"] == expected["minimum_variance"]["positions"]
    assert r["post_trade"]["cash"] == expected["minimum_variance"]["cash"]


def test_cli_review_approve_trace(tmp_path, capsys):
    db = tmp_path / "paper.sqlite"
    html = tmp_path / "review.html"
    base = [
        "--policy",
        str(ROOT / "config/policy.json"),
        "--market",
        str(ROOT / "fixtures/market.json"),
        "--db",
        str(db),
    ]
    assert main([*base, "demo", "--dashboard", str(html)]) == 0
    record = json.loads(capsys.readouterr().out)
    assert record["status"] == "awaiting_approval"
    key = record["proposal_hash"]
    page = html.read_text()
    assert key in page and all(
        title in page
        for title in [
            "Exposure &amp; drift",
            "Historical scenarios",
            "Strategy comparison",
        ]
    )
    assert main([*base, "trace"]) == 0
    assert json.loads(capsys.readouterr().out)["event"] == "proposal_created"
    assert main([*base, "approve", key, "--reviewer", "integration-tester"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "filled"
    assert main([*base, "trace"]) == 0
    assert (
        json.loads(capsys.readouterr().out.splitlines()[-1])["event"]
        == "drift_measured"
    )
    assert main([*base, "demo", "--dashboard", str(html)]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "no_trade"
