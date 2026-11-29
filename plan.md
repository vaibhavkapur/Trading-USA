# Execution Management System — Implementation Plan

**Project 11 of 20 · trading-usa · Status: implemented and verified locally**

## 1. Objective

Implement parent-to-child execution scheduling for US equity orders with configurable TWAP, VWAP and participation-of-volume algorithms in a market replay simulator.

**MVP boundary:** One runnable vertical slice, deterministic offline fixtures, documented assumptions and a demonstrable end-to-end workflow. Optional external integrations must not block the MVP.

## 2. Proposed technology stack

C++20 execution core, Python research and replay, gRPC or CLI, Parquet, Catch2, pytest.

## 3. Architecture

```text
Parent order → strategy scheduler → risk/participation checks → child OMS/simulator → fills and market updates → schedule adaptation → TCA.
```

### Core domain contracts

- `ExecutionMandate`
- `ScheduleSlice`
- `MarketVolumeBucket`
- `ChildOrder`
- `Fill`
- `ExecutionProgress`
- `Benchmark`

Use typed boundaries, explicit error states, and versioned serialized contracts for persistent or cross-process messages.

## 4. Suggested project layout

```text
execution-management-system/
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

- [x] Create deterministic market clock and replay venue; implement market/limit simulation and explicit cost assumptions.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 2 — Core domain

- [x] Implement TWAP slicing with urgency, remaining time and cancel rules.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 3 — Integration and behavior

- [x] Implement historical-profile VWAP and realized-volume POV with no look-ahead; handle zero volume and participation cap.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 4 — Reliability and controls

- [x] Track pending children, parent conservation and missed schedules; add kill switch, halt behavior and strategy comparison.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 5 — Evaluation and release

- [x] Generate arrival-price and VWAP slippage reports; benchmark scheduler latency and write execution assumptions.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

## 6. Testing and acceptance criteria

- [x] Unit and property/regression tests for domain invariants: Test partial fills, stale data, halt, clock jumps, end-of-session and cancel races; enforce parent limit and participation constraints; verify schedule against known market fixtures.
- [x] Integration test of the complete offline workflow with reproducible expected output.
- [x] Verify failures are observable and recovery or safe rejection is documented; avoid silently substituting fabricated data.
- [x] CI runs formatting, linting, build and automated tests on a clean checkout. External integrations are opt-in and skipped clearly without credentials.
- [x] If performance or model quality is relevant, record baseline, test dataset, hardware/runtime, methodology and measured results; targets are hypotheses until benchmarked.

## 7. Portfolio demonstration

Execute the same simulated order with TWAP, VWAP and POV and compare completion, market impact assumptions and implementation shortfall.

Deliver a short demo command or script, architecture diagram, example output, and a README that describes design trade-offs and what was actually measured. Include limitations instead of claiming institutional deployment or profitability.

## 8. Operational and security baseline

- Default to local simulation, historical replay, read-only APIs or explicitly approved paper/sandbox accounts. Live credentials, real-money execution and regulatory certification are out of scope.
- Run the core demo without external credentials using small, committed synthetic fixtures. Keep API keys in environment variables or a secret manager; provide `.env.example` with placeholders only.
- Pin dependencies and source/schema versions. Use UTC internally, exchange-local calendars where relevant, explicit units and decimal/fixed-point arithmetic for monetary ledgers and order quantities.
- Record data provenance, entitlements, timestamps, seed and configuration; do not redistribute restricted market data. Verify broker access, residency eligibility, market-data fees and endpoint behavior before enabling external adapters.
- Write concise ADRs for significant trade-offs, structured logs and an operator-facing error/recovery guide. Never claim live trading results or production-grade compliance from this prototype.


## 9. Reference documentation

- https://databento.com/docs/examples

Reference links are starting points; confirm current versions and terms before implementation. The proposed module names, stack, fixtures and acceptance criteria are design choices, not existing functionality.

## 10. Definition of done

- [x] Clean checkout can build and execute the offline demo with documented commands.
- [x] Core tests pass, including adverse/failure scenarios specific to this project.
- [x] README includes architecture, setup, sample outputs, limitations and benchmark/evaluation results where applicable.
- [x] No secrets, private account data or unlicensed raw datasets are committed.
- [x] External connections, if implemented, are explicitly restricted to the intended read-only or paper/sandbox scope.

## Release verification

A fresh local Git checkout built the release binaries and reproduced the checked-in three-strategy report. CTest passed both native executables and the Python integration suite. AddressSanitizer and UndefinedBehaviorSanitizer passed the same suite in a separate debug build. Formatting and lint checks passed locally. The GitHub Actions workflow is committed for execution when the project is hosted.

The runtime uses a CLI, JSON fixtures and standard-library native test executables. The Python tests also run under pytest. The README records the measured scheduler baseline and links to the execution assumptions and operator guide.
