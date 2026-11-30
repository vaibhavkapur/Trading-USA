from collections import defaultdict
from fractions import Fraction
from .execution import ACTIVE


def valuation(snap):
    qty = defaultdict(int)
    basis = defaultdict(Fraction)
    realized = Fraction()
    for f in snap["fill"]:
        symbol = f["symbol"]
        n = f["quantity"]
        if f["side"] == "buy":
            basis[symbol] += n * f["price_cents"] + f["fee_cents"]
            qty[symbol] += n
        else:
            sold = basis[symbol] * n / qty[symbol]
            realized += n * f["price_cents"] - f["fee_cents"] - sold
            basis[symbol] -= sold
            qty[symbol] -= n
    session = snap["session"]
    quotes = {q["symbol"]: q for q in snap["quote"]}
    stale = [
        s
        for s, n in qty.items()
        if n
        and (
            not quotes[s]["valid"]
            or session["now_ms"] - quotes[s]["at_ms"] > session["policy"]["max_age_ms"]
        )
    ]
    marked = sum(
        Fraction(quotes[s]["bid_cents"] + quotes[s]["ask_cents"], 2) * n
        for s, n in qty.items()
    )
    cash = snap["account"]["cash_cents"]
    reserved = sum(
        (o["quantity"] - o["filled"]) * (o["limit_cents"] + 2)
        for o in snap["order"]
        if o["side"] == "buy" and o["state"] in ACTIVE
    )
    return {
        "nav_cents": None if stale else round(cash + marked),
        "available_cash_cents": cash - reserved,
        "reserved_cash_cents": reserved,
        "realized_cents": round(realized),
        "unrealized_cents": None if stale else round(marked - sum(basis.values())),
        "quality": "stale" if stale else "fresh",
        "stale_symbols": stale,
        "basis": "average cost including fees",
    }
