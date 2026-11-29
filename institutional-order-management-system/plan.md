# Institutional Order Management System — Implementation Plan

**Project 10 of 20 · trading-usa · Status: offline MVP implemented and verified**

The delivered Rust/Axum slice uses SQLite for the transactional journal, outbox and local event stream. Five milestone commits implement the plan. The README records the measured baseline and the operations guide covers recovery. The GitHub Actions workflow is checked in. Its build, lint, test and demo commands passed in a clean local checkout.

## 1. Objective

Implement a durable order lifecycle service with event-sourced state, positions and reconciliation, suitable as a portfolio-scale institutional architecture demonstration.

**MVP boundary:** One runnable vertical slice, deterministic offline fixtures, documented assumptions and a demonstrable end-to-end workflow. Optional external integrations must not block the MVP.

## 2. Proposed technology stack

Rust, Axum, Tokio, PostgreSQL, Kafka/Redpanda, SQLx, proptest, Docker Compose.

## 3. Architecture

```text
REST commands → transactional order journal + outbox → event stream → state/position projections → mock execution gateway → fill ingestion → reconciliation.
```

### Core domain contracts

- `OrderAggregate`
- `OrderCommand`
- `OrderEvent(version, event_id)`
- `Fill(exec_id)`
- `Position`
- `OutboxRecord`
- `ReconciliationBreak`

Use typed boundaries, explicit error states, and versioned serialized contracts for persistent or cross-process messages.

## 4. Suggested project layout

```text
institutional-order-management-system/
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

- [x] Specify state transitions, client idempotency keys, money/quantity precision and event contracts.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 2 — Core domain

- [x] Implement atomic append and outbox publication; enforce optimistic version checks and deduplicated consumer processing.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 3 — Integration and behavior

- [x] Integrate mock gateway for submit/cancel/replace and partial fills; represent unknown outcomes explicitly.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 4 — Reliability and controls

- [x] Build positions, cash/fees and order projections; replay rebuild, snapshots and reconciliation against mock broker statements.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 5 — Evaluation and release

- [x] Add authorization, operational metrics, restart recovery, fault injection and throughput benchmark.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

## 6. Testing and acceptance criteria

- [x] Unit and property/regression tests for domain invariants: Property-test legal transitions and quantity conservation; duplicate/reorder events, concurrent cancels/fills and process crashes; compare replay with live projections; document Kafka at-least-once semantics.
- [x] Integration test of the complete offline workflow with reproducible expected output.
- [x] Verify failures are observable and recovery or safe rejection is documented; avoid silently substituting fabricated data.
- [x] CI runs formatting, linting, build and automated tests on a clean checkout. External integrations are opt-in and skipped clearly without credentials.
- [x] If performance or model quality is relevant, record baseline, test dataset, hardware/runtime, methodology and measured results; targets are hypotheses until benchmarked.

## 7. Portfolio demonstration

Submit an order, partially fill, cancel remainder, crash/restart a consumer and show identical reconstructed order and positions.

Deliver a short demo command or script, architecture diagram, example output, and a README that describes design trade-offs and what was actually measured. Include limitations instead of claiming institutional deployment or profitability.

## 8. Operational and security baseline

- Default to local simulation, historical replay, read-only APIs or explicitly approved paper/sandbox accounts. Live credentials, real-money execution and regulatory certification are out of scope.
- Run the core demo without external credentials using small, committed synthetic fixtures. Keep API keys in environment variables or a secret manager; provide `.env.example` with placeholders only.
- Pin dependencies and source/schema versions. Use UTC internally, exchange-local calendars where relevant, explicit units and decimal/fixed-point arithmetic for monetary ledgers and order quantities.
- Record data provenance, entitlements, timestamps, seed and configuration; do not redistribute restricted market data. Verify broker access, residency eligibility, market-data fees and endpoint behavior before enabling external adapters.
- Write concise ADRs for significant trade-offs, structured logs and an operator-facing error/recovery guide. Never claim live trading results or production-grade compliance from this prototype.


## 9. Reference documentation

- https://kafka.apache.org/documentation/
- https://www.postgresql.org/docs/

Reference links are starting points; confirm current versions and terms before implementation. The proposed module names, stack, fixtures and acceptance criteria are design choices, not existing functionality.

## 10. Definition of done

- [x] Clean checkout can build and execute the offline demo with documented commands.
- [x] Core tests pass, including adverse/failure scenarios specific to this project.
- [x] README includes architecture, setup, sample outputs, limitations and benchmark/evaluation results where applicable.
- [x] No secrets, private account data or unlicensed raw datasets are committed.
- [x] External connections, if implemented, are explicitly restricted to the intended read-only or paper/sandbox scope.
