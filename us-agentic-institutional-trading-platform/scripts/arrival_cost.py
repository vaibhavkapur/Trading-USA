"""Translate stored arrival benchmarks and actual posted fills to TCA's decimal contract."""

import json
import sys
from datetime import datetime, timezone
from decimal import Decimal as D
from tca.costs import order_cost
from tca.domain import ChildFill, ParentOrder, Quote, Side
from tca.market import Market


def ts(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc)


def check(snap):
    costs = {}
    for o in snap["order"]:
        at = ts(o["created_ms"])
        order = ParentOrder(
            o["id"],
            o["algorithm"],
            o["symbol"],
            Side(o["side"].upper()),
            D(o["quantity"]),
            "USD",
            at,
            ts(snap["session"]["now_ms"]),
        )
        quotes = []
        if o["arrival_mid_x2"] is not None:
            mid = D(o["arrival_mid_x2"]) / 200
            quotes = [Quote(o["symbol"], ts(o["benchmark_at_ms"]), mid, mid)]
        fills = [
            ChildFill(
                f["id"],
                o["id"],
                f["venue"],
                ts(f["at_ms"]),
                D(f["quantity"]),
                D(f["price_cents"]) / 100,
                D(f["fee_cents"]) / 100,
            )
            for f in snap["fill"]
            if f["order_id"] == o["id"]
        ]
        result = order_cost(order, fills, Market(quotes, [], 30), [])
        costs[o["id"]] = (
            int(200 * (result.arrival_cost_usd + result.fees_usd)) if quotes else None
        )
    return costs


if __name__ == "__main__":
    print(json.dumps(check(json.load(sys.stdin))))
