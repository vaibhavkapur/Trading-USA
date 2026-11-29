from dataclasses import replace
from datetime import timedelta
from decimal import Decimal

from tca.costs import analyze
from tca.market import QualityFlag


def test_post_fill_changes_only_markout(replay):
    base = analyze(replay)
    fill = base.fills[0]
    mark = base.markouts[0]
    assert fill.effective_spread_bps == Decimal("1.999400")
    assert mark.markout_bps == Decimal("1.999200")
    # Insert a change at the 5s target and another just beyond it.
    q = next(q for q in replay.quotes if q.symbol == "ALFA" and q.ts == mark.target)
    replay.quotes.remove(q)
    replay.quotes.extend(
        [
            replace(q, bid=q.bid + 1, ask=q.ask + 1),
            replace(q, ts=q.ts + timedelta(microseconds=1), bid=q.bid + 9, ask=q.ask + 9),
        ]
    )
    changed = analyze(replay)
    assert changed.orders == base.orders and changed.fills == base.fills
    assert changed.markouts[0].future_mid == mark.future_mid + 1
    assert next(f for f in base.fills if f.fill_id == "F6").effective_spread_bps is None
    assert next(m for m in base.markouts if m.fill_id == "F6").markout_bps > 0


def test_markout_requires_observation_after_fill(replay):
    replay.settings = replace(replay.settings, markout_seconds=1)
    result = analyze(replay)
    assert result.markouts[0].future_mid is None
    obs = next(o for o in result.observations if o.fill_id == "F1" and o.metric == "markout")
    assert obs.benchmark.flag == QualityFlag.NO_FUTURE
