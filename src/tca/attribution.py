from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal, localcontext

from .costs import ZERO, Analysis, bps


@dataclass(frozen=True)
class AttributionBucket:
    dimension: str
    bucket: str
    records: int
    covered_records: int
    filled: Decimal
    unfilled: Decimal
    arrival_cost_usd: Decimal | None
    opportunity_usd: Decimal | None
    fees_usd: Decimal
    shortfall_usd: Decimal | None
    shortfall_bps: Decimal | None


@dataclass(frozen=True)
class Component:
    filled: Decimal
    unfilled: Decimal
    arrival: Decimal | None
    opportunity: Decimal | None
    fees: Decimal
    basis: Decimal | None


def total(values):
    result = ZERO
    for value in values:
        if value is None:
            return None
        result += value
    return result


def attribution(result: Analysis) -> list[AttributionBucket]:
    groups = defaultdict(list)
    with localcontext() as ctx:
        ctx.prec = 64
        parents = {o.order_id: o for o in result.orders}
        for o in result.orders:
            entry = Component(
                o.filled,
                o.unfilled,
                o.arrival_cost_usd,
                o.opportunity_usd,
                o.fees_usd,
                o.decision_notional_usd,
            )
            hour = o.arrival.strftime("%Y-%m-%dT%H:00Z")
            for key in (("strategy", o.strategy), ("symbol", o.symbol), ("arrival_hour_utc", hour)):
                groups[key].append(entry)
            if o.unfilled:
                basis = None if o.arrival_mid is None else o.unfilled * o.arrival_mid
                groups["venue", "(unfilled)"].append(
                    Component(ZERO, o.unfilled, ZERO, o.opportunity_usd, ZERO, basis)
                )
        for f in result.fills:
            anchor = parents[f.order_id].arrival_mid
            basis = None if anchor is None else f.quantity * anchor
            groups["venue", f.venue].append(
                Component(f.quantity, ZERO, f.arrival_cost_usd, ZERO, f.fees_usd, basis)
            )

        rows = []
        for (dimension, bucket), entries in sorted(groups.items()):
            arrival = total(e.arrival for e in entries)
            opp = total(e.opportunity for e in entries)
            fees = sum(e.fees for e in entries)
            shortfall = total([arrival, opp, fees])
            rows.append(
                AttributionBucket(
                    dimension,
                    bucket,
                    len(entries),
                    sum(e.arrival is not None and e.opportunity is not None for e in entries),
                    sum(e.filled for e in entries),
                    sum(e.unfilled for e in entries),
                    arrival,
                    opp,
                    fees,
                    shortfall,
                    bps(shortfall, total(e.basis for e in entries)),
                )
            )
        return rows
