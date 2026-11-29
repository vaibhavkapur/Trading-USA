import asyncio
import json
from decimal import Decimal

import duckdb
import httpx
import pytest
from conftest import ROOT

from tca.api import app_for
from tca.cli import main
from tca.costs import analyze
from tca.domain import DataError
from tca.report import make_report, publish


def test_demo_and_downloads(replay, tmp_path, monkeypatch, capsys):
    destination = tmp_path / "demo"
    monkeypatch.chdir(ROOT)
    monkeypatch.setattr("sys.argv", ["tca", "analyze", "--output", str(destination)])
    assert main() == 0
    assert json.loads(capsys.readouterr().out)["coverage"] == {"covered": 4, "eligible": 5}
    files = {p.name: p.read_bytes() for p in destination.iterdir()}
    assert main() == 0
    assert files == {p.name: p.read_bytes() for p in destination.iterdir()}
    report = json.loads(files["report.json"])
    assert report["coverage"]["fill_mid"] == {"covered": 6, "eligible": 8}
    expected = json.loads((ROOT / "fixtures/expected.json").read_text())
    for row in report["orders"]:
        for k, v in zip(expected["columns"], expected["orders"][row["order_id"]], strict=True):
            assert (None if row[k] is None else Decimal(row[k])) == (
                None if v is None else Decimal(v)
            )
    with duckdb.connect() as db:
        stored = db.read_parquet(str(destination / "orders.parquet"))
        assert stored.aggregate(
            "sum(shortfall_usd), count(shortfall_usd), count(*)"
        ).fetchone() == (Decimal("30.25"), 4, 5)
        assert str(stored.types[stored.columns.index("shortfall_usd")]) == "DECIMAL(38,13)"
    asyncio.run(check_downloads(destination, files))
    (destination / "orders.csv").write_text("changed by user")
    with pytest.raises(DataError, match="select a fresh"):
        publish(destination, make_report(replay, analyze(replay)))
    assert (destination / "orders.csv").read_text() == "changed by user"


def test_venue_reconciliation_and_weighting(replay):
    replay.orders = [o for o in replay.orders if o.strategy != "CONTROL"]
    report = make_report(replay, analyze(replay))
    for dimension in ("symbol", "arrival_hour_utc", "venue", "strategy"):
        rows = [b for b in report["attribution"] if b["dimension"] == dimension]
        assert sum(r["shortfall_usd"] for r in rows) == Decimal("30.25")
        assert sum(r["unfilled"] for r in rows) == 20
        assert sum(r["filled"] for r in rows) == 380
    twap = next(r for r in report["attribution"] if r["bucket"] == "TWAP")
    assert twap["shortfall_usd"] == Decimal("14.95")
    assert twap["shortfall_bps"] == Decimal("9.966667")


def test_empty_market_and_fills(replay, tmp_path):
    replay.fills.clear()
    replay.trades.clear()
    replay.quotes.clear()
    report = make_report(replay, analyze(replay))
    path = publish(tmp_path / "empty-market", report)
    assert path.is_file() and all(o["shortfall_usd"] is None for o in report["orders"])
    with duckdb.connect() as db:
        assert db.read_parquet(str(path.parent / "markouts.parquet")).count("*").fetchone() == (0,)


def test_cli_error_preserves_output(tmp_path, monkeypatch, capsys):
    path = tmp_path / "absent"
    monkeypatch.setattr("sys.argv", ["tca", "analyze", "--input", str(path), "--output", str(path)])
    assert main() == 2
    assert json.loads(capsys.readouterr().err)["event"] == "replay_error"
    assert not path.exists()


async def check_downloads(directory, files):
    transport = httpx.ASGITransport(app=app_for(directory))
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        assert "Strategy comparison" in (await client.get("/")).text
        for name, content in files.items():
            assert (await client.get(f"/{name}")).content == content
        assert (await client.get("/manifest.json")).status_code == 404
        assert (await client.post("/orders.csv")).status_code == 405
