# Options Strategy Engine — Implementation Plan

**Project 03 of 20 · trading-usa · Status: offline call-vertical demo implemented and locally verified. See the [README](README.md) for its scope.**

## 1. Objective

Analyze US listed equity options and bounded-risk multi-leg structures using a reproducible pricing and scenario engine; support simulated or eligible sandbox execution only.

**MVP boundary:** One runnable vertical slice, deterministic offline fixtures, documented assumptions and a demonstrable end-to-end workflow. Optional external integrations must not block the MVP.

## 2. Proposed technology stack

Python, NumPy, SciPy, FastAPI, Plotly, PostgreSQL, Tradier API.

## 3. Architecture

```text
Chain adapter → contract normalization → pricing/Greeks → strategy builder → scenario and margin approximation → preview → paper execution/mock fills.
```

### Core domain contracts

- `OptionContract(OCC-style identifier, expiry, strike, right, multiplier)`
- `Quote`
- `StrategyLeg`
- `ScenarioGrid`
- `StrategyRisk`
- `SpreadOrder`

Use typed boundaries, explicit error states, and versioned serialized contracts for persistent or cross-process messages.

## 4. Suggested project layout

```text
options-strategy-engine/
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

- [ ] Create synthetic chains and normalize expirations, strikes, multipliers, bid/ask and quote time.
- [ ] Add focused tests and commit a working increment.
- [ ] Update the README with commands, assumptions and known limitations.

### Phase 2 — Core domain

- [ ] Implement expiration payoff, European Black-Scholes benchmark and Greeks; document American exercise/dividend limitations; optionally add binomial pricing.
- [ ] Add focused tests and commit a working increment.
- [ ] Update the README with commands, assumptions and known limitations.

### Phase 3 — Integration and behavior

- [ ] Build vertical spreads, iron condors and covered calls with eligibility checks; estimate max loss only where assumptions justify it.
- [ ] Add focused tests and commit a working increment.
- [ ] Update the README with commands, assumptions and known limitations.

### Phase 4 — Reliability and controls

- [ ] Add spot/volatility/time scenario grids, liquidity checks, multi-leg net price and sandbox order preview where supported.
- [ ] Add focused tests and commit a working increment.
- [ ] Update the README with commands, assumptions and known limitations.

### Phase 5 — Evaluation and release

- [ ] Add UI, persisted strategy snapshots, expiry/assignment simulation and evaluation notebook.
- [ ] Add focused tests and commit a working increment.
- [ ] Update the README with commands, assumptions and known limitations.

## 6. Testing and acceptance criteria

- [ ] Unit and property/regression tests for domain invariants: Golden payoff cases and finite-difference Greeks; verify net premium signs and contract multipliers; handle zero time, missing quotes, early assignment and partial leg execution; no naked/unbounded-risk orders in MVP.
- [ ] Integration test of the complete offline workflow with reproducible expected output.
- [ ] Verify failures are observable and recovery or safe rejection is documented; avoid silently substituting fabricated data.
- [ ] CI runs formatting, linting, build and automated tests on a clean checkout. External integrations are opt-in and skipped clearly without credentials.
- [ ] If performance or model quality is relevant, record baseline, test dataset, hardware/runtime, methodology and measured results; targets are hypotheses until benchmarked.

## 7. Portfolio demonstration

Compare a bull call spread and iron condor using synthetic quotes; show payoff diagram, max-loss assumptions, Greeks and sandbox preview.

Deliver a short demo command or script, architecture diagram, example output, and a README that describes design trade-offs and what was actually measured. Include limitations instead of claiming institutional deployment or profitability.

## 8. Operational and security baseline

- Default to local simulation, historical replay, read-only APIs or explicitly approved paper/sandbox accounts. Live credentials, real-money execution and regulatory certification are out of scope.
- Run the core demo without external credentials using small, committed synthetic fixtures. Keep API keys in environment variables or a secret manager; provide `.env.example` with placeholders only.
- Pin dependencies and source/schema versions. Use UTC internally, exchange-local calendars where relevant, explicit units and decimal/fixed-point arithmetic for monetary ledgers and order quantities.
- Record data provenance, entitlements, timestamps, seed and configuration; do not redistribute restricted market data. Verify broker access, residency eligibility, market-data fees and endpoint behavior before enabling external adapters.
- Write concise ADRs for significant trade-offs, structured logs and an operator-facing error/recovery guide. Never claim live trading results or production-grade compliance from this prototype.


## 9. Reference documentation

- https://docs.tradier.com/brokerage-api/markets/get-options-chains
- https://docs.tradier.com/brokerage-api/getting-started

Reference links are starting points; confirm current versions and terms before implementation. The proposed module names, stack, fixtures and acceptance criteria are design choices, not existing functionality.

## 10. Definition of done

- [ ] Clean checkout can build and execute the offline demo with documented commands.
- [ ] Core tests pass, including adverse/failure scenarios specific to this project.
- [ ] README includes architecture, setup, sample outputs, limitations and benchmark/evaluation results where applicable.
- [ ] No secrets, private account data or unlicensed raw datasets are committed.
- [ ] External connections, if implemented, are explicitly restricted to the intended read-only or paper/sandbox scope.
