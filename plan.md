# Multi-Broker Trading Engine — Implementation Plan

**Project 02 of 20 · trading-usa · Status: implemented and locally verified**

## 1. Objective

Unify US brokerage APIs behind a canonical order interface while preserving differences in supported instruments, order types and session semantics.

**MVP boundary:** One runnable vertical slice, deterministic offline fixtures, documented assumptions and a demonstrable end-to-end workflow. Optional external integrations must not block the MVP.

## 2. Proposed technology stack

Python, FastAPI, asyncio, PostgreSQL, Redis, Alpaca SDK, IBKR TWS API, Tradier REST, pytest.

## 3. Architecture

```text
Client → order API → capability/risk checks → broker selector → adapter → broker event ingestion → canonical status projector → reconciliation. Use mock adapters by default.
```

### Core domain contracts

- `InstrumentId`
- `BrokerCapabilities`
- `OrderIntent`
- `BrokerOrderMapping`
- `Fill`
- `AccountSnapshot`
- `ReconciliationDiff`

Use typed boundaries, explicit error states, and versioned serialized contracts for persistent or cross-process messages.

## 4. Suggested project layout

```text
multi-broker-trading-engine/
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

- [x] Define canonical instrument/order types, capability matrix and adapter protocol (submit, cancel, status, positions).
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 2 — Core domain

- [x] Build deterministic mock brokers and contract tests with partial fills, rejects and disconnects.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 3 — Integration and behavior

- [x] Implement Alpaca paper adapter; add Tradier sandbox and IBKR paper adapters when eligible; otherwise use recorded fixtures.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 4 — Reliability and controls

- [x] Add persistent client-order IDs, transactional outbox, uncertain-state reconciliation and broker-specific rate limits.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 5 — Evaluation and release

- [x] Expose unified REST API and event stream; document capability mismatches, operational runbooks and demo routing rules.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

## 6. Testing and acceptance criteria

- [x] Unit and property/regression tests for domain invariants: Contract suite per adapter; reject unsupported capabilities; inject timeouts and duplicate fills; verify no blind retry or automatic failover of an ambiguous submission; account totals reconcile to fixture truth.
- [x] Integration test of the complete offline workflow with reproducible expected output.
- [x] Verify failures are observable and recovery or safe rejection is documented; avoid silently substituting fabricated data.
- [x] CI runs formatting, linting, build and automated tests on a clean checkout. External integrations are opt-in and skipped clearly without credentials.
- [x] If performance or model quality is relevant, record baseline, test dataset, hardware/runtime, methodology and measured results; targets are hypotheses until benchmarked.

## 7. Portfolio demonstration

Submit a simulated equity order to each broker, cancel one, trigger a timeout and recover through reconciliation without duplicating an order.

Deliver a short demo command or script, architecture diagram, example output, and a README that describes design trade-offs and what was actually measured. Include limitations instead of claiming institutional deployment or profitability.

## 8. Operational and security baseline

- Default to local simulation, historical replay, read-only APIs or explicitly approved paper/sandbox accounts. Live credentials, real-money execution and regulatory certification are out of scope.
- Run the core demo without external credentials using small, committed synthetic fixtures. Keep API keys in environment variables or a secret manager; provide `.env.example` with placeholders only.
- Pin dependencies and source/schema versions. Use UTC internally, exchange-local calendars where relevant, explicit units and decimal/fixed-point arithmetic for monetary ledgers and order quantities.
- Record data provenance, entitlements, timestamps, seed and configuration; do not redistribute restricted market data. Verify broker access, residency eligibility, market-data fees and endpoint behavior before enabling external adapters.
- Write concise ADRs for significant trade-offs, structured logs and an operator-facing error/recovery guide. Never claim live trading results or production-grade compliance from this prototype.


## 9. Reference documentation

- https://docs.alpaca.markets/
- https://www.interactivebrokers.com/docs/
- https://docs.tradier.com/brokerage-api/getting-started

Reference links are starting points; confirm current versions and terms before implementation. The proposed module names, stack, fixtures and acceptance criteria are design choices, not existing functionality.

## 10. Definition of done

- [x] Clean checkout can build and execute the offline demo with documented commands.
- [x] Core tests pass, including adverse/failure scenarios specific to this project.
- [x] README includes architecture, setup, sample outputs, limitations and benchmark/evaluation results where applicable.
- [x] No secrets, private account data or unlicensed raw datasets are committed.
- [x] External connections, if implemented, are explicitly restricted to the intended read-only or paper/sandbox scope.
