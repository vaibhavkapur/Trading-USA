# Multi-Broker Trading Engine

Python 3.12 project for US equity and ETF orders. Run `uv sync --frozen` and `uv run pytest` from this directory. Schema v1 uses whole shares and USD. The capability matrix describes the supported adapter subset for DAY orders.

The Alpaca, Tradier and IBKR fixture brokers persist their own execution records. Replay covers partial fills, exchange rejection, cancellation and disconnect after acceptance. See `fixtures/market.json` for symbols and fixed prices.

The optional Alpaca adapter calls the v2 paper HTTPS endpoint. Its contract tests use an in-process HTTP transport. The read-only remote smoke test requires both paper credentials and `RUN_PAPER_SMOKE=1`. Tradier and IBKR use synthetic fixture replay.
