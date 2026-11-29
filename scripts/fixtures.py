"""Recreate the authored tapes. Prices in USD, quantities in BTC."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
START = 1735689600000


def tape(regime, mids, depth, spread):
    records = [
        dict(
            schema_version=1,
            venue="coinbase",
            product="BTC/USD",
            source="synthetic",
            regime=regime,
            tick_usd="1",
            lot_btc="0.001",
            seed=None,
            entitlement="project-authored synthetic data",
        )
    ]
    sequences = {"l2_data": 0, "market_trades": 0}

    def append(ms, channel, event):
        records.append(
            dict(
                ts_ms=START + ms,
                frame=dict(channel=channel, sequence_num=sequences[channel], events=[event]),
            )
        )
        sequences[channel] += 1

    old = set()
    for i, mid in enumerate(mids):
        current = {
            ("bid", mid - spread),
            ("offer", mid + spread),
            ("bid", mid - 12),
            ("offer", mid + 12),
        }
        updates = [
            dict(side=side, price_level=str(p), new_quantity="0")
            for side, p in sorted(old - current)
        ]
        updates.extend(
            dict(side=side, price_level=str(p), new_quantity=depth) for side, p in sorted(current)
        )
        append(
            i * 200,
            "l2_data",
            dict(type="update" if i else "snapshot", product_id="BTC-USD", updates=updates),
        )
        old = current
        if i == len(mids) - 1:
            break
        maker = "BUY" if i % 8 in (0, 1, 2, 3, 7) else "SELL"
        # The tape deliberately contains runs of same-side flow and price reversals.
        sizes = ["0.003", "0.001" if i % 3 == 1 else "0.006"]
        for j, size in enumerate(sizes):
            p = mid + (-spread if maker == "BUY" else spread)
            append(
                i * 200 + (20, 150)[j],
                "market_trades",
                dict(
                    type="update",
                    trades=[
                        dict(
                            product_id="BTC-USD",
                            side=maker,
                            price=str(p),
                            size=size,
                            trade_id=str(i * 2 + j),
                        )
                    ],
                ),
            )
    return "".join(json.dumps(row, separators=(",", ":")) + "\n" for row in records)


if __name__ == "__main__":
    for regime, offsets, depth, spread in [
        ("calm_deep", [0, 0, 1, 1, 0, -1, -1, 0, 1, 0, 0, 1, 0], "0.006", 2),
        ("volatile_thin", [0, -3, -12, -38, -46, -27, -5, 20, 8, -11, 15, 5, -3], "0.001", 3),
    ]:
        (ROOT / "fixtures" / (regime + ".jsonl")).write_text(
            tape(regime, [60000 + d for d in offsets], depth, spread)
        )
