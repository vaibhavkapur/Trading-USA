# Prediction Market Analytics — Implementation Plan

**Project 17 of 20 · trading-usa · Status: implemented and verified locally**

## 1. Objective

Build a read-only analytics platform for event-contract market probabilities, liquidity and forecast calibration using public or demo data and synthetic fixtures.

**MVP boundary:** One runnable vertical slice, deterministic offline fixtures, documented assumptions and a demonstrable end-to-end workflow. Optional external integrations must not block the MVP.

## 2. Proposed technology stack

Python, FastAPI, Kalshi API adapter, DuckDB/PostgreSQL, pandas, Plotly.

## 3. Architecture

```text
Market catalog → quote/trade snapshots → normalized event contracts → probability and liquidity metrics → settlement/resolution validation → calibration dashboard.
```

### Core domain contracts

- `Event`
- `MarketContract`
- `QuoteSnapshot`
- `ForecastObservation`
- `Resolution`
- `CalibrationBucket`

Use typed boundaries, explicit error states, and versioned serialized contracts for persistent or cross-process messages.

## 4. Suggested project layout

```text
prediction-market-analytics/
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

- [x] Implement fixture-first market catalog with contract rules, close times, settlement sources and yes/no payoff conventions.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 2 — Core domain

- [x] Add read-only API adapter after checking current access rules; handle pagination, rate limits and stale markets.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 3 — Integration and behavior

- [x] Compute implied price-based probabilities, spreads, depth and volume; avoid treating thin market prices as calibrated forecasts.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 4 — Reliability and controls

- [x] Build settled-market evaluation with Brier score, log loss and reliability bins; exclude void or ambiguous resolutions.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 5 — Evaluation and release

- [x] Add cross-market consistency checks and interactive historical dashboard; do not implement live order submission.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

## 6. Testing and acceptance criteria

- [x] Unit and property/regression tests for domain invariants: Test binary payout math, complement bounds, stale/empty books, resolved/void states, and time-aligned observations; use no post-resolution information in forecasts; quantify sample coverage.
- [x] Integration test of the complete offline workflow with reproducible expected output.
- [x] Verify failures are observable and recovery or safe rejection is documented; avoid silently substituting fabricated data.
- [x] CI runs formatting, linting, build and automated tests on a clean checkout. External integrations are opt-in and skipped clearly without credentials.
- [x] If performance or model quality is relevant, record baseline, test dataset, hardware/runtime, methodology and measured results; targets are hypotheses until benchmarked.

## 7. Portfolio demonstration

Show historical or synthetic event probabilities over time, compare calibration against resolved outcomes and display liquidity warnings.

Deliver a short demo command or script, architecture diagram, example output, and a README that describes design trade-offs and what was actually measured. Include limitations instead of claiming institutional deployment or profitability.

## 8. Operational and security baseline

- Default to local simulation, historical replay, read-only APIs or explicitly approved paper/sandbox accounts. Live credentials, real-money execution and regulatory certification are out of scope.
- Run the core demo without external credentials using small, committed synthetic fixtures. Keep API keys in environment variables or a secret manager; provide `.env.example` with placeholders only.
- Pin dependencies and source/schema versions. Use UTC internally, exchange-local calendars where relevant, explicit units and decimal/fixed-point arithmetic for monetary ledgers and order quantities.
- Record data provenance, entitlements, timestamps, seed and configuration; do not redistribute restricted market data. Verify broker access, residency eligibility, market-data fees and endpoint behavior before enabling external adapters.
- Write concise ADRs for significant trade-offs, structured logs and an operator-facing error/recovery guide. Never claim live trading results or production-grade compliance from this prototype.


## 9. Reference documentation

- https://docs.kalshi.com/

Reference links are starting points; confirm current versions and terms before implementation. The proposed module names, stack, fixtures and acceptance criteria are design choices, not existing functionality.

## 10. Definition of done

- [x] Clean checkout can build and execute the offline demo with documented commands.
- [x] Core tests pass, including adverse/failure scenarios specific to this project.
- [x] README includes architecture, setup, sample outputs, limitations and benchmark/evaluation results where applicable.
- [x] No secrets, private account data or unlicensed raw datasets are committed.
- [x] External connections, if implemented, are explicitly restricted to the intended read-only or paper/sandbox scope.

## Verification record

The clean-checkout workflow passed locally, including formatting, linting, the offline suite, source and wheel builds, and the installed-wheel demo. The wheel produced a byte-identical dashboard from outside the checkout. The optional anonymous demo-catalog smoke test passed separately. Browser checks exercised chart selection, filters, empty books and mobile layout with page networking disabled. GitHub Actions is configured for pushes and pull requests. See the [README](README.md) for measured results and reproduction commands.
