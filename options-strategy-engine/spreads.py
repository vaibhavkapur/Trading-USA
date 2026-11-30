"""European call vertical on a synthetic chain. Monetary inputs are USD cents per share."""

import argparse
import json
import math

MULTIPLIER = 100


def call(spot, strike, years, volatility, rate=0.0):
    if min(spot, strike, volatility, years) <= 0:
        raise ValueError("positive spot, strike, volatility and time required")
    sigma_t = volatility * math.sqrt(years)
    d1 = (math.log(spot / strike) + (rate + volatility**2 / 2) * years) / sigma_t
    d2 = d1 - sigma_t
    cdf = lambda z: (1 + math.erf(z / math.sqrt(2))) / 2
    density = math.exp(-d1 * d1 / 2) / math.sqrt(2 * math.pi)
    return {
        "mark_cents": spot * cdf(d1) - strike * math.exp(-rate * years) * cdf(d2),
        "delta": cdf(d1),
        "gamma_per_cent": density / (spot * sigma_t),
        "vega_cents_per_unit_vol": spot * density * math.sqrt(years),
    }


def vertical(
    low=10000, high=10500, long_ask=270, short_bid=95, contracts=1, short_fills=1
):
    if any(
        type(v) is not int
        for v in (low, high, long_ask, short_bid, contracts, short_fills)
    ):
        raise ValueError("integral quotes and contracts required")
    if not (
        0 < low < high
        and 0 <= short_bid < long_ask
        and long_ask - short_bid < high - low
        and 0 < contracts <= 100
        and 0 <= short_fills <= contracts
    ):
        raise ValueError("invalid call debit spread or unmatched short leg")
    debit = MULTIPLIER * (contracts * long_ask - short_fills * short_bid)
    prices = sorted(
        {0, low - 100 if low >= 100 else 0, low, (low + high) // 2, high, high + 100}
    )
    grid = [
        {
            "spot_cents": s,
            "expiry_pnl_cents": MULTIPLIER
            * (contracts * max(s - low, 0) - short_fills * max(s - high, 0))
            - debit,
        }
        for s in prices
    ]
    return {
        "schema_version": 1,
        "mode": "simulation",
        "strategy": "call debit vertical",
        "multiplier": MULTIPLIER,
        "long_fills": contracts,
        "short_fills": short_fills,
        "net_debit_cents": debit,
        "max_loss_cents": debit,
        "unpaired_long": contracts - short_fills,
        "max_profit_cents": (high - low) * contracts * MULTIPLIER - debit
        if short_fills == contracts
        else None,
        "scenarios": grid,
        "long_greeks": call(low, low, 30 / 365, 0.2),
        "short_greeks": call(low, high, 30 / 365, 0.2),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contracts", type=int, default=2)
    parser.add_argument("--short-fills", type=int, default=1)
    args = parser.parse_args()
    print(json.dumps(vertical(contracts=args.contracts, short_fills=args.short_fills)))
