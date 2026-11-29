# Crypto Market Making Simulator — Implementation Plan

**Project 18 of 20 · trading-usa · Status: implemented (offline MVP)**

## 1. Objective

Model a passive two-sided quoting strategy on digital-asset markets with inventory control and realistic queue/latency assumptions, without real orders.

**MVP boundary:** One runnable vertical slice, deterministic offline fixtures, documented assumptions and a demonstrable end-to-end workflow. Optional external integrations must not block the MVP.

## 2. Proposed technology stack

Rust or C++20 matching/replay core, Python analytics, Coinbase and Kraken public WebSocket adapters, Parquet.

## 3. Architecture

```text
Public feed or synthetic events → venue-specific book builder → quote policy → simulated queue/fill engine → inventory and risk → PnL/markout analytics.
```

### Core domain contracts

- `BookUpdate`
- `QuoteIntent`
- `SimOrder`
- `QueueEstimate`
- `Fill`
- `Inventory`
- `PnLAttribution`

Use typed boundaries, explicit error states, and versioned serialized contracts for persistent or cross-process messages.

## 4. Suggested project layout

```text
crypto-market-making-simulator/
├── plan.md
├── README.md
├── src/                 # domain, adapters, application entry point
├── tests/               # unit, integration and regression tests
├── fixtures/            # synthetic data and expected outputs
├── config/              # checked-in non-secret settings
├── scripts/             # demo and benchmark runners
├── docs/                # architecture, ADRs, limitations
└── .env.example         # placeholders only, if required
```

Add the language-specific manifest/build files and a Dockerfile or Compose configuration only where useful. Keep this project independently runnable within the monorepo.

## 5. Implementation milestones

### Phase 1 — Foundation

- [x] Build synthetic replay and normalized instrument/tick/lot metadata; implement Coinbase and Kraken public feed adapters with venue-specific recovery.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 2 — Core domain

- [x] Maintain snapshots/deltas, sequence/checksum validation where supported, reconnect and stale-feed handling.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 3 — Integration and behavior

- [x] Implement fixed-spread baseline and inventory-skewed quotes; limit quote size and inventory; avoid modeling manipulative behavior.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 4 — Reliability and controls

- [x] Build conservative simulated fill/queue model, fees, cancel latency and adverse selection; keep all order traffic local.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 5 — Evaluation and release

- [x] Compare quote policies across volatility/liquidity regimes; report realized/unrealized PnL, inventory and markouts.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

## 6. Testing and acceptance criteria

- [x] Unit and property/regression tests for domain invariants: Test gap recovery, tick/lot rounding, inventory caps, crossing quotes and delayed cancellation; reconcile PnL with ledger; test optimistic vs conservative fills; label all performance simulated.
- [x] Integration test of the complete offline workflow with reproducible expected output.
- [x] Verify failures are observable and recovery or safe rejection is documented; avoid silently substituting fabricated data.
- [x] CI runs formatting, linting, build and automated tests on a clean checkout. External integrations are opt-in and skipped clearly without credentials.
- [x] If performance or model quality is relevant, record baseline, test dataset, hardware/runtime, methodology and measured results; targets are hypotheses until benchmarked.

## 7. Portfolio demonstration

Replay a volatile synthetic BTC/USD session and show quote changes, inventory limits, markouts and the impact of fees.

Deliver a short demo command or script, architecture diagram, example output, and a README that describes design trade-offs and what was actually measured. Include limitations instead of claiming institutional deployment or profitability.

## 8. Operational and security baseline

- Default to local simulation, historical replay, read-only APIs or explicitly approved paper/sandbox accounts. Live credentials, real-money execution and regulatory certification are out of scope.
- Run the core demo without external credentials using small, committed synthetic fixtures. Keep API keys in environment variables or a secret manager; provide `.env.example` with placeholders only.
- Pin dependencies and source/schema versions. Use UTC internally, exchange-local calendars where relevant, explicit units and decimal/fixed-point arithmetic for monetary ledgers and order quantities.
- Record data provenance, entitlements, timestamps, seed and configuration; do not redistribute restricted market data. Verify broker access, residency eligibility, market-data fees and endpoint behavior before enabling external adapters.
- Write concise ADRs for significant trade-offs, structured logs and an operator-facing error/recovery guide. Never claim live trading results or production-grade compliance from this prototype.


## 9. Reference documentation

- https://help.coinbase.com/en/developer-platform/websocket-feeds/advanced-trade
- https://docs.kraken.com/

Reference links are starting points; confirm current versions and terms before implementation. The proposed module names, stack, fixtures and acceptance criteria are design choices, not existing functionality.

## 10. Definition of done

- [x] Clean checkout can build and execute the offline demo with documented commands.
- [x] Core tests pass, including adverse/failure scenarios specific to this project.
- [x] README includes architecture, setup, sample outputs, limitations and benchmark/evaluation results where applicable.
- [x] No secrets, private account data or unlicensed raw datasets are committed.
- [x] External connections, if implemented, are explicitly restricted to the intended read-only or paper/sandbox scope.

Verification commands, measured results and assumptions are recorded in [README.md](README.md). CI is configured for a clean checkout. Public socket smoke tests remain opt-in.
