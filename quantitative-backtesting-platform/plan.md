# Quantitative Backtesting Platform — Implementation Plan

**Project 16 of 20 · trading-usa · Status: implemented and verified locally**

## 1. Objective

Build a reproducible experiment-management layer around QuantConnect LEAN, with point-in-time inputs and standardized evaluation of US equity strategies.

**MVP boundary:** One runnable vertical slice, deterministic offline fixtures, documented assumptions and a demonstrable end-to-end workflow. Optional external integrations must not block the MVP.

## 2. Proposed technology stack

Python, QuantConnect LEAN (C# engine), Docker, FastAPI/CLI, DuckDB, MLflow.

## 3. Architecture

```text
Versioned strategy + dataset + config → LEAN runner → fills/portfolio time series → metric evaluator → run registry → report/dashboard.
```

### Core domain contracts

- `StrategyConfig`
- `DatasetManifest`
- `RunSpec(engine_version, seed, hashes)`
- `Trade`
- `EquityPoint`
- `EvaluationMetrics`

Use typed boundaries, explicit error states, and versioned serialized contracts for persistent or cross-process messages.

## 4. Suggested project layout

```text
quantitative-backtesting-platform/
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

- [x] Pin LEAN engine revision and configure a local run with synthetic or licensed data; document local CLI/account requirements.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 2 — Core domain

- [x] Implement baseline buy-and-hold, moving-average and mean-reversion strategies; configure fee, slippage, fill and exchange-hours models.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 3 — Integration and behavior

- [x] Create run launcher with immutable config/data/engine hashes and artifacts; normalize output metrics.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 4 — Reliability and controls

- [x] Implement walk-forward splits, warm-up handling, delisting/corporate actions and benchmark comparisons; keep test sets isolated.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 5 — Evaluation and release

- [x] Add experiment registry, reproducible reports, parameter search budget and CI smoke run with tiny synthetic fixture.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

## 6. Testing and acceptance criteria

- [x] Unit and property/regression tests for domain invariants: Compare against hand-computed simple trades; assert no pre-signal fills or post-cutoff data; test corporate actions, fees, holidays and reproducible runs; report Sharpe convention, drawdown and turnover.
- [x] Integration test of the complete offline workflow with reproducible expected output.
- [x] Verify failures are observable and recovery or safe rejection is documented; avoid silently substituting fabricated data.
- [x] CI runs formatting, linting, build and automated tests on a clean checkout. External integrations are opt-in and skipped clearly without credentials.
- [x] If performance or model quality is relevant, record baseline, test dataset, hardware/runtime, methodology and measured results; targets are hypotheses until benchmarked.

## 7. Portfolio demonstration

Launch three strategies on a fixed dataset, inspect a run manifest, compare net returns and drawdowns, and reproduce one run from its configuration.

Deliver a short demo command or script, architecture diagram, example output, and a README that describes design trade-offs and what was actually measured. Include limitations instead of claiming institutional deployment or profitability.

## 8. Operational and security baseline

- Default to local simulation, historical replay, read-only APIs or explicitly approved paper/sandbox accounts. Live credentials, real-money execution and regulatory certification are out of scope.
- Run the core demo without external credentials using small, committed synthetic fixtures. Keep API keys in environment variables or a secret manager; provide `.env.example` with placeholders only.
- Pin dependencies and source/schema versions. Use UTC internally, exchange-local calendars where relevant, explicit units and decimal/fixed-point arithmetic for monetary ledgers and order quantities.
- Record data provenance, entitlements, timestamps, seed and configuration; do not redistribute restricted market data. Verify broker access, residency eligibility, market-data fees and endpoint behavior before enabling external adapters.
- Write concise ADRs for significant trade-offs, structured logs and an operator-facing error/recovery guide. Never claim live trading results or production-grade compliance from this prototype.


## 9. Reference documentation

- https://www.quantconnect.com/docs/v2/lean-engine/getting-started
- https://github.com/QuantConnect/Lean

Reference links are starting points; confirm current versions and terms before implementation. The proposed module names, stack, fixtures and acceptance criteria are design choices, not existing functionality.

## 10. Definition of done

- [x] Clean checkout can build and execute the offline demo with documented commands.
- [x] Core tests pass, including adverse/failure scenarios specific to this project.
- [x] README includes architecture, setup, sample outputs, limitations and benchmark/evaluation results where applicable.
- [x] No secrets, private account data or unlicensed raw datasets are committed.
- [x] External connections, if implemented, are explicitly restricted to the intended read-only or paper/sandbox scope.

## Verification record

The offline and pinned LEAN runners matched all three strategies on the 19-session fixture, including cash, shares, equity and fills. A fresh local checkout built the distribution and exercised the installed CLI. The five milestone commits and subsequent native-engine verification are in this project’s Git history. GitHub Actions is configured for future pushes and pull requests. See [README.md](README.md) for commands, measured results and scope.
