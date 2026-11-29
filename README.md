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
