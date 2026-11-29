# Transaction Cost Analysis Engine

Historical USD equity replay with matched synthetic TWAP and VWAP orders. Python 3.12 is required.

## Setup

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
pytest
```

Quantities are positive decimal shares. Prices are USD per share. Fees are signed total USD per fill, including negative rebates. Timestamps carry an explicit UTC offset and normalize to UTC. Positive execution costs are adverse for both buys and sells. The hand-authored fixture includes a partial buy, a sell, a stale execution quote and an unmatched control instrument.

Replay inputs use a versioned manifest and four normalized CSVs. The reader rejects invalid records and duplicate quote timestamps. Midpoints use the last observation at or before the requested timestamp, within the configured maximum age. The market VWAP window includes trades at both parent endpoints.

The decision benchmark is the arrival midpoint. Shortfall adds signed executed slippage, signed opportunity cost on unfilled shares at the explicit parent horizon, and fill fees. Shortfall bps use the full parent quantity at arrival. Arrival slippage bps use only the executed quantity at arrival. VWAP deviation compares executed notional with executed shares valued at market VWAP. Missing required inputs yield nulls.

Effective spread is twice the side-adjusted execution price minus midpoint difference, in bps of the contemporaneous midpoint. The separate markout output measures the side-adjusted change from the fill price to the midpoint as of fill time plus five seconds, in bps of fill price. A positive markout favors the trader. A valid markout requires an observation strictly after the fill.
