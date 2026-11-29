# Nasdaq Order Book Reconstruction — Implementation Plan

**Project 07 of 20 · trading-usa · Status: implemented (offline MVP)**

## 1. Objective

Implement a native Nasdaq TotalView-ITCH binary parser and reconstruct an order-level limit order book from replayed events.

**MVP boundary:** One runnable vertical slice, deterministic offline fixtures, documented assumptions and a demonstrable end-to-end workflow. Optional external integrations must not block the MVP.

## 2. Proposed technology stack

C++20, CMake, Catch2, libFuzzer, Python reference implementation, optional Arrow/Parquet.

## 3. Architecture

```text
Framed binary file → bounded decoder → message dispatcher → order-ID map and price-level queues → top-of-book snapshots → replay/benchmark output.
```

### Core domain contracts

- `ITCH message variants`
- `OrderRef`
- `PriceLevel`
- `BookState`
- `SessionEvent`
- `ReplayCheckpoint`

Use typed boundaries, explicit error states, and versioned serialized contracts for persistent or cross-process messages.

## 4. Suggested project layout

```text
nasdaq-order-book-reconstruction/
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

- [x] Pin the current ITCH 5.0 specification and framing format; create synthetic binary fixtures and Python oracle.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 2 — Core domain

- [x] Decode supported message types with explicit endian/length checks; handle system events and stock directory; skip only documented unsupported types.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 3 — Integration and behavior

- [x] Apply add, execution, cancel, delete, replace; maintain per-order remaining size and level aggregates; treat non-displayed trades separately.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 4 — Reliability and controls

- [x] Add file replay, snapshots, malformed input diagnostics, recovery rules for feed gaps and deterministic hashes.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 5 — Evaluation and release

- [x] Profile parser/book separately; compare optimized implementation to oracle; write limitations for historical versus live transports.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

## 6. Testing and acceptance criteria

- [x] Unit and property/regression tests for domain invariants: Golden binary fixtures, truncation fuzzing, unknown-order handling, aggregate quantity invariants and replay equality; benchmark messages/sec and latency distribution with hardware details.
- [x] Integration test of the complete offline workflow with reproducible expected output.
- [x] Verify failures are observable and recovery or safe rejection is documented; avoid silently substituting fabricated data.
- [x] CI runs formatting, linting, build and automated tests on a clean checkout. External integrations are opt-in and skipped clearly without credentials.
- [x] If performance or model quality is relevant, record baseline, test dataset, hardware/runtime, methodology and measured results; targets are hypotheses until benchmarked.

## 7. Portfolio demonstration

Replay a synthetic ITCH file, show top-of-book changes, intentionally truncate a message and demonstrate safe failure.

Deliver a short demo command or script, architecture diagram, example output, and a README that describes design trade-offs and what was actually measured. Include limitations instead of claiming institutional deployment or profitability.

## 8. Operational and security baseline

- Default to local simulation, historical replay, read-only APIs or explicitly approved paper/sandbox accounts. Live credentials, real-money execution and regulatory certification are out of scope.
- Run the core demo without external credentials using small, committed synthetic fixtures. Keep API keys in environment variables or a secret manager; provide `.env.example` with placeholders only.
- Pin dependencies and source/schema versions. Use UTC internally, exchange-local calendars where relevant, explicit units and decimal/fixed-point arithmetic for monetary ledgers and order quantities.
- Record data provenance, entitlements, timestamps, seed and configuration; do not redistribute restricted market data. Verify broker access, residency eligibility, market-data fees and endpoint behavior before enabling external adapters.
- Write concise ADRs for significant trade-offs, structured logs and an operator-facing error/recovery guide. Never claim live trading results or production-grade compliance from this prototype.


## 9. Reference documentation

- https://www.nasdaqtrader.com/content/technicalsupport/specifications/dataproducts/NQTVITCHSpecification_5.0.pdf
- https://www.nasdaqtrader.com/

Reference links are starting points; confirm current versions and terms before implementation. The proposed module names, stack, fixtures and acceptance criteria are design choices, not existing functionality.

## 10. Definition of done

- [x] Clean checkout can build and execute the offline demo with documented commands.
- [x] Core tests pass, including adverse/failure scenarios specific to this project.
- [x] README includes architecture, setup, sample outputs, limitations and benchmark/evaluation results where applicable.
- [x] No secrets, private account data or unlicensed raw datasets are committed.
- [x] External connections, if implemented, are explicitly restricted to the intended read-only or paper/sandbox scope.
