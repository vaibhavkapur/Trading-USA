# ETF Arbitrage Simulator — Implementation Plan

**Project 13 of 20 · trading-usa · Status: implemented**

## 1. Objective

Study deviations between a simulated US ETF market price and a synchronized estimate of basket value, after realistic transaction costs and execution uncertainty.

**MVP boundary:** One runnable vertical slice, deterministic offline fixtures, documented assumptions and a demonstrable end-to-end workflow. Optional external integrations must not block the MVP.

## 2. Proposed technology stack

Python, NumPy, Polars, DuckDB, SciPy, event replay, Plotly.

## 3. Architecture

```text
Point-in-time basket + constituent quotes → indicative basket value → cost-aware signal → multi-leg fill simulator → inventory/hedge tracking → PnL attribution.
```

### Core domain contracts

- `BasketVersion`
- `ConstituentWeight`
- `ETFQuote`
- `BasketValuation`
- `ArbitrageSignal`
- `LegFill`
- `InventoryExposure`

Use typed boundaries, explicit error states, and versioned serialized contracts for persistent or cross-process messages.

## 4. Suggested project layout

```text
etf-arbitrage-simulator/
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

- [x] Build synthetic ETF and constituent feeds with share quantities, cash component, corporate actions and time-varying spread.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 2 — Core domain

- [x] Calculate per-share basket estimate, bid/ask bounds and quote freshness; distinguish estimate from official NAV.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 3 — Integration and behavior

- [x] Model hedge notional, fees, slippage, borrow assumptions and execution latency; only simulate executable opportunities.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 4 — Reliability and controls

- [x] Simulate partial legs, inventory and tracking error; introduce funding and creation/redemption assumptions without claiming authorized participant access.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 5 — Evaluation and release

- [x] Run sensitivity experiments and compare gross deviations with net outcomes; build dashboard and reproducible notebook.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

## 6. Testing and acceptance criteria

- [x] Unit and property/regression tests for domain invariants: Test basket normalization and splits, stale constituents, mismatched timestamps, fees larger than apparent edge and leg imbalance; enforce cash/position accounting; report sensitivity to model assumptions.
- [x] Integration test of the complete offline workflow with reproducible expected output.
- [x] Verify failures are observable and recovery or safe rejection is documented; avoid silently substituting fabricated data.
- [x] CI is configured to run formatting, linting, build and automated tests on a clean checkout. External integrations are opt-in and skipped clearly without credentials.
- [x] If performance or model quality is relevant, record baseline, test dataset, hardware/runtime, methodology and measured results; targets are hypotheses until benchmarked.

## 7. Portfolio demonstration

Replay an artificial ETF dislocation, show the price-versus-basket gap and demonstrate why an apparently profitable trade may be negative after costs.

Deliver a short demo command or script, architecture diagram, example output, and a README that describes design trade-offs and what was actually measured. Include limitations instead of claiming institutional deployment or profitability.

## 8. Operational and security baseline

- Default to local simulation, historical replay, read-only APIs or explicitly approved paper/sandbox accounts. Live credentials, real-money execution and regulatory certification are out of scope.
- Run the core demo without external credentials using small, committed synthetic fixtures. Keep API keys in environment variables or a secret manager; provide `.env.example` with placeholders only.
- Pin dependencies and source/schema versions. Use UTC internally, exchange-local calendars where relevant, explicit units and decimal/fixed-point arithmetic for monetary ledgers and order quantities.
- Record data provenance, entitlements, timestamps, seed and configuration; do not redistribute restricted market data. Verify broker access, residency eligibility, market-data fees and endpoint behavior before enabling external adapters.
- Write concise ADRs for significant trade-offs, structured logs and an operator-facing error/recovery guide. Never claim live trading results or production-grade compliance from this prototype.


## 9. Reference documentation

- https://www.sec.gov/
- https://databento.com/docs

Reference links are starting points; confirm current versions and terms before implementation. The proposed module names, stack, fixtures and acceptance criteria are design choices, not existing functionality.

## 10. Definition of done

- [x] Clean checkout can build and execute the offline demo with documented commands.
- [x] Core tests pass, including adverse/failure scenarios specific to this project.
- [x] README includes architecture, setup, sample outputs, limitations and benchmark/evaluation results where applicable.
- [x] No secrets, private account data or unlicensed raw datasets are committed.
- [x] External connections, if implemented, are explicitly restricted to the intended read-only or paper/sandbox scope.
