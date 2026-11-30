"""Run under the allocation sibling's installed package and native dependency lock."""

import json
import sys
from datetime import datetime, timezone
from decimal import Decimal as D
from portfolio_manager.domain import InvestmentPolicy, PortfolioSnapshot
from portfolio_manager.optimizer import AllocationTarget
from portfolio_manager.rebalance import orders_for, project


def allocate(data):
    pair, account, quotes = data["pair"], data["account"], data["quotes"]
    policy = InvestmentPolicy.parse(
        dict(
            schema_version=1,
            benchmark="equal_weight",
            assets={s: dict(cap="0.05", lot="1", risk_budget="0.5") for s in pair},
            cash_target="0.92",
            cash_floor="0.90",
            max_turnover="0.10",
            drift_threshold="0.005",
            shrinkage="0",
            cost_bps="10",
            approval_ttl_seconds=90,
        )
    )
    prices = {q["symbol"]: D(q["ask_cents"]) / 100 for q in quotes}
    snap = PortfolioSnapshot.parse(
        dict(
            as_of=datetime.fromtimestamp(
                data["now_ms"] / 1000, timezone.utc
            ).isoformat(),
            cash=str(D(account["cash_cents"]) / 100),
            prices={s: str(prices[s]) for s in pair},
            positions={s: str(account["positions"].get(s, 0)) for s in pair},
        ),
        policy,
    )
    weights = {s: D("0.04") for s in pair} | {"CASH": D("0.92")}
    target = AllocationTarget(
        "fixed_long_only_overlay", weights, D(0), "no forecast used"
    )
    orders = orders_for(snap, target, policy)
    projection = project(snap, orders, policy)
    book = {q["symbol"]: q for q in quotes}
    return {
        "weights": {s: str(w) for s, w in weights.items()},
        "projected_cash_usd": str(projection.snapshot.cash),
        "orders": [
            dict(
                symbol=o.symbol,
                side="buy" if o.quantity > 0 else "sell",
                quantity=int(abs(o.quantity)),
                limit_cents=book[o.symbol][
                    "ask_cents" if o.quantity > 0 else "bid_cents"
                ],
                algorithm="TWAP",
            )
            for o in orders
        ],
    }


if __name__ == "__main__":
    print(json.dumps(allocate(json.load(sys.stdin))))
