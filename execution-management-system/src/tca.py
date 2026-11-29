"""Arrival and tape benchmarks. All intermediate prices and costs are exact."""

from dataclasses import dataclass
from decimal import Decimal, localcontext
from fractions import Fraction
from typing import Optional


def shown(value, places):
    if value is None:
        return None
    fraction = Fraction(value)
    with localcontext() as ctx:
        ctx.prec = 60
        number = Decimal(fraction.numerator) / Decimal(fraction.denominator)
        return f"{number:.{places}f}"


def midpoint(row, max_age):
    if row["halted"] or row["quote_age_s"] > max_age:
        return None
    return Fraction(row["bid_mills"] + row["ask_mills"], 2)


@dataclass(frozen=True)
class Benchmark:
    arrival: Optional[Fraction]
    vwap: Optional[Fraction]
    close: Optional[Fraction]
    missing_buckets: int

    @classmethod
    def from_market(cls, rows, max_age):
        end = max(rows)
        missing = end + 1 - len(rows)
        volume = sum(b["volume"] for b in rows.values())
        traded = sum(b["volume"] * b["traded_mills"] for b in rows.values())
        vwap = Fraction(traded, volume) if volume and not missing else None
        return cls(midpoint(rows[0], max_age), vwap, midpoint(rows[end], max_age), missing)


def dollars(mills):
    return shown(Fraction(mills, 1000), 4) if mills is not None else None


def summarize(config, events, benchmark):
    fills = [e for e in events if e["event"] == "fill"]
    total = sum(e["shares"] for e in fills)
    notional = sum(e["shares"] * e["price_mills"] for e in fills)
    fees = sum(e["fee_mills"] for e in fills)
    unfilled = config["shares"] - total
    direction = 1 if config["side"] == "buy" else -1
    average = Fraction(notional, total) if total else None
    arrival = benchmark.arrival

    def slippage_bps(price):
        if average is None or price is None:
            return None
        return shown(direction * (average - price) * 10000 / price, 4)

    executed = direction * (notional - total * arrival) + fees if arrival is not None else None
    opportunity = None
    if not unfilled:
        opportunity = 0
    elif arrival is not None and benchmark.close is not None:
        opportunity = direction * unfilled * (benchmark.close - arrival)
    shortfall = executed + opportunity if executed is not None and opportunity is not None else None
    progress = [e for e in events if e["event"] == "progress"]
    return {
        "status": progress[-1]["status"],
        "filled": total,
        "unfilled": unfilled,
        "completion_pct": shown(Fraction(100 * total, config["shares"]), 2),
        "behind_at_observed_closes": sum(e["behind"] > 0 for e in progress),
        "peak_deficit_shares": max(e["behind"] for e in progress),
        "missing_buckets": benchmark.missing_buckets,
        "notional_mills": notional,
        "fees_mills": fees,
        "modeled_impact_mills": total * config["impact_mills"],
        "arrival_usd": dollars(arrival),
        "tape_vwap_usd": dollars(benchmark.vwap),
        "close_mid_usd": dollars(benchmark.close),
        "avg_fill_usd": shown(average / 1000, 6) if average is not None else None,
        "arrival_slippage_bps": slippage_bps(arrival),
        "vwap_slippage_bps": slippage_bps(benchmark.vwap),
        "executed_shortfall_usd": dollars(executed),
        "opportunity_cost_usd": dollars(opportunity),
        "implementation_shortfall_usd": dollars(shortfall),
    }
