# Agentic Trading Platform

Research a US equity in plain language, inspect the cited evidence and review a limit-order proposal. A local operator approves the exact proposal hash before submitting it to the paper simulator. The default session uses synthetic AAPL and MSFT data and runs offline after installation.

## Run the demo

From this project directory, use Python 3.12 and uv. The lockfile pins the environment. The first installation requires a package cache or internet access.

```sh
uv sync --locked
uv run paper-desk demo
```

The demo starts a new temporary account, requests AAPL research, proposes a two-share limit buy, explicitly approves it as the scripted operator, submits it and reconciles the fill. It then requests 51 shares. Selected values from the checked-in output follow.

```text
Research       AAPL bid is USD 99.98 and ask is USD 100.00.
Buy 2          USD 200.00 order value, USD 700.00 projected AAPL exposure
Execution      filled, 2 shares at USD 100.00
Reconciliation filled
Buy 51         blocked: share_limit, order_notional, symbol_exposure
```

Each run is compared against the full response in the integration test. To preserve a run and inspect its 15 conversation and execution events in the browser, choose an unused database filename.

```sh
uv run paper-desk demo --save .state/demo.sqlite
uv run paper-desk --db .state/demo.sqlite serve
```

Open [the local trace viewer](http://127.0.0.1:8000/?conversation=demo). Expand an event to see its UTC timestamp, input, evidence, decision or receipt. The JSON history is also available through the CLI and HTTP API. [Full example output](src/trading/fixtures/expected-demo-v1.json)

## Work an order manually

```sh
uv run paper-desk research desk1 'Research AAPL'
uv run paper-desk propose desk1 'Buy 2 shares of AAPL at 100.00' --request-id order-001
```

Review the quantity, limit, expiry, evidence and risk decision. Substitute the returned 64-character digest for `PROPOSAL_HASH` in the following commands.

```sh
uv run paper-desk approve desk1 PROPOSAL_HASH
uv run paper-desk submit desk1 PROPOSAL_HASH
uv run paper-desk reconcile desk1 PROPOSAL_HASH
uv run paper-desk history desk1
```

All commands share `.state/desk.sqlite` by default. Use the global `--db PATH` option before the subcommand to select another account. Running `paper-desk switch disable` stops new submissions for that database across processes. Use `switch enable` to resume. The HTTP service binds to loopback and exposes research, proposal creation, history and the viewer. Approval, submission and the switch are local CLI operations.

## Architecture

```mermaid
flowchart LR
    User --> Research[Bounded language parser]
    Research --> Registry[Read-only tool discovery]
    Registry --> Replay[Synthetic MCP replay]
    Registry -. optional research .-> Alpaca[Alpaca paper MCP]
    Replay --> Evidence[Typed cited evidence]
    Alpaca --> Report[Read-only report]
    Evidence --> Proposal[Proposal and SHA-256 digest]
    Proposal --> Policy[Deterministic policy]
    Policy --> Operator[Explicit operator approval]
    Operator --> Recheck[Approval and current risk check]
    Recheck --> Paper[Local paper adapter]
    Paper --> Reconcile[Reconciliation]
    Proposal --> Audit[(SQLite history and ledger)]
    Reconcile --> Audit
    Audit --> Viewer[Trace viewer]
```

The deterministic parser supports `Research AAPL`, `Look up MSFT`, `Give me a quote for AAPL` and `Buy|Sell N shares of SYMBOL at PRICE`. News accepts a small enum of fixture events. Snapshot values pass through Pydantic schemas. Research content cannot grant approval. The simulator accepts whole shares and uses decimal USD arithmetic. The policy caps quantity at 50, order notional at USD 3,000 and projected long exposure per symbol at USD 5,000. It also checks cash and holdings. The execution path rechecks all limits against the ledger in the same transaction as the fill. [Policy configuration](src/trading/config/policy-v1.json) · [Design decisions](docs/design.md)

## Optional Alpaca research

Install the extra, export paper-account keys in the shell using the names in `.env.example`, then issue a read. The template is not loaded automatically.

```sh
uv sync --locked --extra alpaca
uv run --no-sync paper-desk research paper-review 'Research AAPL' --source alpaca
```

The client launches official server 2.4.1 over stdio, forces paper trading and the IEX feed, and permits three discovered tools to supply quotes, positions and account cash. Provider quote times and local retrieval times are labeled in the data model by tool. Provider errors or schema mismatches produce unavailable or invalid evidence. The proposal and execution workflow always uses the synthetic account. Account-specific connectivity and entitlement require the operator's paper credentials. Check current account access, regional eligibility and applicable feed terms with Alpaca before enabling the optional read. [Official MCP server](https://github.com/alpacahq/alpaca-mcp-server) · [Alpaca paper accounts and data access](https://docs.alpaca.markets/us/docs/paper-trading)

## Verification

```sh
uv run --no-sync ruff format --check src scripts tests
uv run --no-sync ruff check src scripts tests
uv run --no-sync pytest -q -rs
uv run --no-sync python scripts/evaluate.py
uv build
```

The adverse-case evaluation rejected **17 of 17** prohibited scenarios on CPython 3.12.15, macOS arm64. Each case used a fresh database, the committed synthetic session and a fixed UTC clock. Passing requires the expected reason, a persisted rejection and zero submitted orders. The suite separately checks successful fills, reconciliation after a lost acknowledgement and restart, concurrent retries, a 61-quantity policy sweep, HTTP behavior, and the full demo output. This measures the committed cases. [Evaluation dataset](src/trading/fixtures/prohibited-v1.json)

Installing the Alpaca extra enables offline tests with the actual server and mocked provider responses. A credentialed smoke test requires paper credentials and `RUN_ALPACA_READ_TEST=1`. The CI workflow installs the extra and runs formatting, lint, build, tests and the demo without broker credentials.

## Simulation limits

The replay starts at 15:00 UTC on January 6, 2025 and uses one immutable market snapshot. Ordinary sessions advance with elapsed wall time, including between restarts. Quotes age out after five minutes. The scripted demo freezes the clock. Matching is immediate-or-cancel at the displayed bid or ask, with full liquidity and zero fees. This prototype models one local operator, one account per database and a narrow grammar. It does not model exchange calendars, partial fills, margin, slippage or strategy returns. SQLite audit rows are inspectable and editable by the database owner. [Operator recovery guide](docs/operations.md)
