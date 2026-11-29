# Multi-Broker Trading Engine

Submit a US equity or ETF order through one REST interface, inspect the selected broker and reconcile its executions against cash and positions. The default mode uses three durable fixture brokers. The optional Alpaca paper mode uses a dedicated account and a separate state directory.

## Run the demo

From this project directory on Linux or macOS, use Python 3.12 and uv. The first dependency installation needs a populated uv cache or internet access.

```sh
uv sync --frozen
./scripts/demo.sh
```

The demo runs the FastAPI handlers in-process against fresh temporary databases. It uses the fixed UTC instant and synthetic prices in `fixtures/market.json`. Every run starts with $100,000 per broker and emits the same JSON. The full expected result is in [expected-demo.json](fixtures/expected-demo.json).

- **Alpaca** fills four DEMO shares at $100.25. Closing cash is $99,599.
- **Tradier** fills two of four PART shares at $50.50. Cancellation removes the remaining two. Closing cash is $99,899.
- **IBKR** accepts a four-share LOST limit order and fills it at $25. The submit connection drops. Lookup by the original client ID recovers the fill. Closing cash is $99,900.

The demo records three submission attempts and three execution deltas. Cash and position differences are zero at every broker after reconciliation.

## Run the API

```sh
uv run --frozen multi-broker serve --data-dir state
```

Open [interactive API documentation](http://127.0.0.1:8000/docs), or use these commands in another terminal.

```sh
curl -sS http://127.0.0.1:8000/v1/orders -H 'Content-Type: application/json' \
  -d '{"client_order_id":"example-01","instrument":{"symbol":"LOST"},"side":"buy","quantity":4,"order_type":"limit","limit_price":"30.00","broker":"ibkr"}'
curl -sS http://127.0.0.1:8000/v1/orders/example-01
curl -sS -X POST http://127.0.0.1:8000/v1/orders/example-01/reconcile
curl -sS http://127.0.0.1:8000/v1/accounts/ibkr
curl -N http://127.0.0.1:8000/v1/events/stream
```

`GET /v1/brokers` returns the enabled adapter matrix. Use `POST /v1/orders/{id}/cancel` to request cancellation. Order GETs read the local projection. Reconciliation explicitly refreshes it from the broker. Events support JSON pagination with `?after=SEQ&limit=N`, or SSE with `Last-Event-ID`. Use `?follow=false` for a bounded SSE replay.

## Routing and scope

A client may specify a broker. Otherwise the selector chooses the first capable adapter in the checked-in priority order, Alpaca, Tradier, then IBKR. Routing is fixed for the lifetime of a client order ID. The configured adapter subsets are deliberately small.

- **Alpaca** accepts fixture or paper equity and ETF market and limit orders. Extended-hours eligibility requires a limit order.
- **Tradier fixture** accepts regular-session equity market and limit orders.
- **IBKR fixture** accepts regular and extended-eligible equity and ETF limit orders.

All orders use DAY duration, whole shares and USD. Prices and execution values use decimal arithmetic. Per-order controls cap quantity at 100 shares and quantity times limit price at $25,000. Market orders have a share cap only. Session indicates execution eligibility. The simulator uses a fixed snapshot and does not advance a trading calendar. Sells may create negative positions. Buying power, borrowing costs, settlement, fees, liquidity and execution-time guarantees are outside the model.

## Architecture

```text
REST → validate intent and capabilities → persist route + outbox → claim command
                                                                    ↓
SSE / event history ← journal + fill ledger ← project report ← broker adapter
                                               ↑                    │
                                               └── client-ID lookup ┘

opening balance + ledger executions ↔ independent broker account snapshot
```

The local dispatcher uses SQLite transactions for its outbox, fills and resumable event stream. A separate SQLite database stores simulated broker truth. Full decision records and recovery procedures are in the [operator guide](docs/operations.md).

## Optional Alpaca paper account

The CLI requires an explicit flag and paper credentials from the environment. Supply them through your shell or secret manager. Use a dedicated, idle USD paper account and a new data directory for its opening snapshot.

```sh
uv run --frozen multi-broker serve --alpaca-paper --data-dir paper-state
```

This mode enables Alpaca alone. Startup reads the account, checks trading status and binds the journal to its account ID. The adapter uses the fixed Alpaca paper HTTPS origin with redirects disabled. Confirm paper-account access, applicable residency terms and market-data entitlements in the broker dashboard before enabling it. The engine requests no quote feed. Paper account cash and positions are separate HTTP reads and may briefly disagree during execution. [Alpaca paper account documentation](https://docs.alpaca.markets/us/docs/paper-trading) · [Order semantics](https://docs.alpaca.markets/us/docs/orders-at-alpaca) · [Lookup by client ID](https://docs.alpaca.markets/us/reference/getorderbyclientorderid)

Tradier and IBKR replay hand-authored broker-shaped messages from [the fixture set](fixtures/broker-frames.json). The examples contain synthetic IDs and prices and require no account or market-data license. Connected Tradier and TWS access were outside this implementation's verified account scope. [Tradier environments](https://docs.tradier.com/brokerage-api/getting-started) · [IBKR API documentation](https://www.interactivebrokers.com/docs/)

## Verification and measurements

```sh
uv run --frozen ruff format --check .
uv run --frozen ruff check .
uv run --frozen pytest -q -rs
uv build --no-build-isolation
```

The tests cover broker contracts, exact fixture output through REST, duplicate and stale broker reports, concurrent clients, process restart, crash boundaries, rate limits, ledger conservation and event-stream resume. The external read-only smoke test requires `RUN_PAPER_SMOKE=1` and both paper credentials. Hosted CI runs the offline checks on push and pull request.

On macOS 26.5.1 arm64 with CPython 3.12.15, ten sequential in-process demo runs after one warm-up took 87–814 ms, with a median of 426 ms. Each timed run created fresh local databases, executed the three-order fixture, reconciled accounts and cleaned up. These timings include SQLite and filesystem work. They measure the local demo only.
