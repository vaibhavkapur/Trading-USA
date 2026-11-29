from datetime import timedelta
from decimal import Decimal

from tca.market import Market, QualityFlag


def test_causal_boundaries_and_window(replay):
    m = Market(list(reversed(replay.quotes)), replay.trades, 3)
    start = replay.orders[0].arrival
    assert m.midpoint("ALFA", start - timedelta(microseconds=1)).flag == QualityFlag.MISSING
    assert m.midpoint("ALFA", start + timedelta(seconds=3)).value == 100
    stale = m.midpoint("ALFA", start + timedelta(seconds=3, microseconds=1))
    assert stale.value is None and stale.flag == QualityFlag.STALE and stale.observed_at == start
    assert m.midpoint("GAP", start).flag == QualityFlag.UNMATCHED
    assert m.window_vwap(
        "ALFA", start + timedelta(seconds=10), start + timedelta(seconds=20)
    ).value == Decimal("100.08")
