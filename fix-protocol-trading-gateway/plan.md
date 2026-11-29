# FIX Protocol Trading Gateway — Implementation Plan

**Project 09 of 20 · trading-usa · Status: implemented and locally verified**

## 1. Objective

Build a FIX 4.4 initiator and local exchange/broker acceptor with persistent session state and canonical order translation.

**MVP boundary:** One runnable vertical slice, deterministic offline fixtures, documented assumptions and a demonstrable end-to-end workflow. Optional external integrations must not block the MVP.

## 2. Proposed technology stack

C++20, QuickFIX/C++, CMake, PostgreSQL or file store, Catch2, Docker Compose.

## 3. Architecture

```text
OMS client → canonical translator → FIX initiator → local FIX acceptor → matching simulator → ExecutionReport → deduplication/state projection.
```

### Core domain contracts

- `FixSession`
- `NewOrderSingle`
- `CancelRequest`
- `ExecutionReport`
- `ClOrdID/OrigClOrdID mapping`
- `SessionJournal`

Use typed boundaries, explicit error states, and versioned serialized contracts for persistent or cross-process messages.

## 4. Suggested project layout

```text
fix-protocol-trading-gateway/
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

- [x] Configure local initiator/acceptor, logon/logout, heartbeat, sequence numbers and persistent message store.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 2 — Core domain

- [x] Implement NewOrderSingle, cancel and execution reports; validate required fields and supported order types.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 3 — Integration and behavior

- [x] Add partial fills, replace (if supported), reject, duplicate report handling and order lifecycle mapping.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 4 — Reliability and controls

- [x] Test resend requests, gap fills, reconnects, sequence recovery and duplicate application messages; distinguish session from business rejects.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 5 — Evaluation and release

- [x] Add structured logs, metrics, reproducible packet/session fixtures and integration demo; isolate credentials for any future certified venue.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

## 6. Testing and acceptance criteria

- [x] Unit and property/regression tests for domain invariants: Verify sequence continuity across restart, idempotent execution reports, cancel/replace chains, malformed messages and unexpected disconnects; no external FIX venue access assumed.
- [x] Integration test of the complete offline workflow with reproducible expected output.
- [x] Verify failures are observable and recovery or safe rejection is documented; avoid silently substituting fabricated data.
- [x] CI runs formatting, linting, build and automated tests on a clean checkout. External integrations are opt-in and skipped clearly without credentials.
- [x] If performance or model quality is relevant, record baseline, test dataset, hardware/runtime, methodology and measured results; targets are hypotheses until benchmarked.

## 7. Portfolio demonstration

Start local initiator and acceptor, submit and partially fill an order, reconnect and recover sequence state.

Deliver a short demo command or script, architecture diagram, example output, and a README that describes design trade-offs and what was actually measured. Include limitations instead of claiming institutional deployment or profitability.

## 8. Operational and security baseline

- Default to local simulation, historical replay, read-only APIs or explicitly approved paper/sandbox accounts. Live credentials, real-money execution and regulatory certification are out of scope.
- Run the core demo without external credentials using small, committed synthetic fixtures. Keep API keys in environment variables or a secret manager; provide `.env.example` with placeholders only.
- Pin dependencies and source/schema versions. Use UTC internally, exchange-local calendars where relevant, explicit units and decimal/fixed-point arithmetic for monetary ledgers and order quantities.
- Record data provenance, entitlements, timestamps, seed and configuration; do not redistribute restricted market data. Verify broker access, residency eligibility, market-data fees and endpoint behavior before enabling external adapters.
- Write concise ADRs for significant trade-offs, structured logs and an operator-facing error/recovery guide. Never claim live trading results or production-grade compliance from this prototype.


## 9. Reference documentation

- https://quickfixengine.org/c/documentation/
- https://www.fixtrading.org/

Reference links are starting points; confirm current versions and terms before implementation. The proposed module names, stack, fixtures and acceptance criteria are design choices, not existing functionality.

## 10. Definition of done

- [x] Clean checkout can build and execute the offline demo with documented commands.
- [x] Core tests pass, including adverse/failure scenarios specific to this project.
- [x] README includes architecture, setup, sample outputs, limitations and benchmark/evaluation results where applicable.
- [x] No secrets, private account data or unlicensed raw datasets are committed.
- [x] External connections, if implemented, are explicitly restricted to the intended read-only or paper/sandbox scope.

## Verification record

The standalone project builds from its bundled QuickFIX/C++ release archive. CTest exercises the domain tests, cold restart, packet-level recovery and end-to-end demo. The README records the local benchmark and the operator guide covers error handling. GitHub Actions is configured for pushes and pull requests. Verification for this release was performed locally on macOS.
