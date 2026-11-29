"""Standalone trusted template executed by the isolated Python interpreter."""

import json
import resource
import sys


def restrict(event, args):
    if event == "open" or event.startswith(("socket.", "subprocess.", "ctypes.", "os.", "urllib.")):
        raise PermissionError("worker capability denied")


def fee(notional, bps):
    return (notional * bps + 9999) // 10000


def simulate(spec, eligible, bars):
    cash = spec["capital_cents"]
    rate = spec["fee_bps"]
    # Budget includes a fee rounded up to the next cent.
    budget = cash * spec["allocation_bps"] // 10000
    position = budget * 10000 // (bars[0]["open_cents"] * (10000 + rate)) if eligible else 0
    ledger = []
    for i, bar in enumerate(bars):
        bought = position if i == 0 else 0
        sold = position if i == len(bars) - 1 else 0
        purchase = bought * bar["open_cents"]
        sale = sold * bar["close_cents"]
        fees = fee(purchase, rate) + fee(sale, rate)
        cash += sale - purchase - fees
        shares = position - sold
        ledger.append(
            {
                "session": bar["session"],
                "bought": bought,
                "sold": sold,
                "shares": shares,
                "cash_cents": cash,
                "fees_cents": fees,
                "equity_cents": cash + shares * bar["close_cents"],
            }
        )
    return ledger


def main():
    resource.setrlimit(resource.RLIMIT_CPU, (2, 2))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    if sys.platform.startswith("linux"):
        resource.setrlimit(resource.RLIMIT_AS, (128 * 1024**2,) * 2)
    sys.addaudithook(restrict)
    raw = sys.stdin.buffer.read(65537)
    if len(raw) > 65536:
        raise ValueError("oversized request")
    request = json.loads(raw)
    if (
        request["schema_version"] != 1
        or request["spec"]["template"] != "sales-growth-hold-v1"
        or not 1 <= len(request["bars"]) <= 252
    ):
        raise ValueError("invalid worker request")
    result = simulate(request["spec"], request["eligible"], request["bars"])
    print(json.dumps({"schema_version": 1, "ledger": result}))


if __name__ == "__main__":
    main()
