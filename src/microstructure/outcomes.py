"""Backward as-of lookup at the horizon, within the observable continuous book."""

from bisect import bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass

from .domain import MS
from .features import WindowFeatures


@dataclass(frozen=True, slots=True)
class TradeOutcome:
    session: str
    instrument: str
    scope: str
    venue: str
    sequence: int
    ts_event: int
    horizon_ms: int
    sign_source: str
    side: int | None
    effective_spread_bp: float | None
    markout_bp: float | None
    future_mid_usd: float | None
    asof_event_ns: int | None
    reason: str


def label_trades(rows: list[WindowFeatures], horizons: list[int]):
    by_scope = defaultdict(list)
    ends = defaultdict(dict)
    for row in rows:
        by_scope[row.session, row.instrument, row.scope].append(row)
        if row.scope == row.venue:
            ends[row.session, row.instrument][row.venue] = row.ts_event
    results = []
    for (session, symbol, scope), timeline in sorted(by_scope.items()):
        timestamps = [row.ts_event for row in timeline]
        observed_end = (
            min(ends[session, symbol].values()) if scope == "COMPOSITE" else timestamps[-1]
        )
        for trade in timeline:
            if trade.kind != "trade":
                continue
            effective = None
            if trade.mid_usd is not None and trade.side is not None:
                effective = (
                    2 * trade.side * (trade.price_usd - trade.mid_usd) / trade.mid_usd * 10000
                )
            for horizon in horizons:
                target = trade.ts_event + horizon * MS
                markout = future_mid = asof = None
                if trade.mid_usd is None:
                    reason = "entry_" + trade.status
                elif trade.side is None:
                    reason = "unknown_sign"
                elif target > observed_end:
                    reason = "outside_observation"
                else:
                    future = timeline[bisect_right(timestamps, target) - 1]
                    if future.mid_usd is None:
                        reason = "horizon_" + future.status
                    elif target > future.expires_ns:
                        reason = "horizon_stale"
                    elif trade.epoch != future.epoch:
                        reason = "interrupted"
                    else:
                        reason = "covered"
                        asof, future_mid = future.ts_event, future.mid_usd
                        markout = (
                            trade.side * (future_mid - trade.price_usd) / trade.mid_usd * 10000
                        )
                results.append(
                    TradeOutcome(
                        session,
                        symbol,
                        scope,
                        trade.venue,
                        trade.sequence,
                        trade.ts_event,
                        horizon,
                        trade.sign_source,
                        trade.side,
                        effective,
                        markout,
                        future_mid,
                        asof,
                        reason,
                    )
                )
    return results


def coverage(outcomes):
    groups = defaultdict(list)
    for row in outcomes:
        groups[row.session, row.instrument, row.scope, row.horizon_ms].append(row)
    summaries = []
    for (session, symbol, scope, horizon), trades in sorted(groups.items()):
        reasons = Counter(t.reason for t in trades)
        covered = reasons["covered"]
        effective = [t.effective_spread_bp for t in trades if t.effective_spread_bp is not None]
        summaries.append(
            {
                "session": session,
                "instrument": symbol,
                "scope": scope,
                "horizon_ms": horizon,
                "trades": len(trades),
                "covered": covered,
                "coverage": covered / len(trades),
                "effective_count": len(effective),
                "mean_effective_spread_bp": sum(effective) / len(effective) if effective else None,
                "mean_markout_bp": sum(t.markout_bp for t in trades if t.markout_bp is not None)
                / covered
                if covered
                else None,
                "reasons": dict(sorted(reasons.items())),
            }
        )
    return summaries
