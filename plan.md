# AI Portfolio Manager — Implementation Plan

**Project 15 of 20 · trading-usa · Status: planned**

## 1. Objective

Generate transparent portfolio allocation and rebalancing proposals using deterministic optimization and an AI explanation layer, with explicit human approval for paper trades.

**MVP boundary:** One runnable vertical slice, deterministic offline fixtures, documented assumptions and a demonstrable end-to-end workflow. Optional external integrations must not block the MVP.

## 2. Proposed technology stack

Python, CVXPY, NumPy, FastAPI, Alpaca paper API, PostgreSQL, LLM structured outputs.

## 3. Architecture

```text
Holdings + price history + policy → expected-return/covariance inputs → constrained optimizer → target weights → trade list → risk/approval → paper adapter → drift monitor.
```

### Core domain contracts

- `PortfolioSnapshot`
- `InvestmentPolicy`
- `OptimizerInput`
- `AllocationTarget`
- `RebalanceProposal`
- `Approval`
- `DriftEvent`

Use typed boundaries, explicit error states, and versioned serialized contracts for persistent or cross-process messages.

## 4. Suggested project layout

```text
ai-portfolio-manager/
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

- [ ] Define portfolio objectives, benchmark, allowed assets, long-only weight caps, cash floor and turnover limits; use synthetic data first.
- [ ] Add focused tests and commit a working increment.
- [ ] Update the README with commands, assumptions and known limitations.

### Phase 2 — Core domain

- [ ] Implement equal-weight, minimum-variance and risk-budget baselines; use shrunk covariance and clearly label expected-return assumptions.
- [ ] Add focused tests and commit a working increment.
- [ ] Update the README with commands, assumptions and known limitations.

### Phase 3 — Integration and behavior

- [ ] Add transaction cost estimate, integer/fractional rounding per capability, cash feasibility and rebalance triggers.
- [ ] Add focused tests and commit a working increment.
- [ ] Update the README with commands, assumptions and known limitations.

### Phase 4 — Reliability and controls

- [ ] Implement AI explanation grounded in optimizer output; require hash-bound approval and deterministic risk gate for paper execution.
- [ ] Add focused tests and commit a working increment.
- [ ] Update the README with commands, assumptions and known limitations.

### Phase 5 — Evaluation and release

- [ ] Build dashboard for exposure, drift and historical scenario comparison; evaluate sensitivity, failure cases and turnover.
- [ ] Add focused tests and commit a working increment.
- [ ] Update the README with commands, assumptions and known limitations.

## 6. Testing and acceptance criteria

- [ ] Unit and property/regression tests for domain invariants: Check sum of weights and constraints, covariance singularity, infeasible policy, missing quotes and stale approvals; ensure explanations do not contradict computed allocation; report net and gross results separately.
- [ ] Integration test of the complete offline workflow with reproducible expected output.
- [ ] Verify failures are observable and recovery or safe rejection is documented; avoid silently substituting fabricated data.
- [ ] CI runs formatting, linting, build and automated tests on a clean checkout. External integrations are opt-in and skipped clearly without credentials.
- [ ] If performance or model quality is relevant, record baseline, test dataset, hardware/runtime, methodology and measured results; targets are hypotheses until benchmarked.

## 7. Portfolio demonstration

Compare equal-weight and minimum-variance allocations, trigger a simulated drift threshold, approve the resulting paper rebalance and inspect trace.

Deliver a short demo command or script, architecture diagram, example output, and a README that describes design trade-offs and what was actually measured. Include limitations instead of claiming institutional deployment or profitability.

## 8. Operational and security baseline

- Default to local simulation, historical replay, read-only APIs or explicitly approved paper/sandbox accounts. Live credentials, real-money execution and regulatory certification are out of scope.
- Run the core demo without external credentials using small, committed synthetic fixtures. Keep API keys in environment variables or a secret manager; provide `.env.example` with placeholders only.
- Pin dependencies and source/schema versions. Use UTC internally, exchange-local calendars where relevant, explicit units and decimal/fixed-point arithmetic for monetary ledgers and order quantities.
- Record data provenance, entitlements, timestamps, seed and configuration; do not redistribute restricted market data. Verify broker access, residency eligibility, market-data fees and endpoint behavior before enabling external adapters.
- Write concise ADRs for significant trade-offs, structured logs and an operator-facing error/recovery guide. Never claim live trading results or production-grade compliance from this prototype.


## 9. Reference documentation

- https://docs.alpaca.markets/
- https://www.cvxpy.org/

Reference links are starting points; confirm current versions and terms before implementation. The proposed module names, stack, fixtures and acceptance criteria are design choices, not existing functionality.

## 10. Definition of done

- [ ] Clean checkout can build and execute the offline demo with documented commands.
- [ ] Core tests pass, including adverse/failure scenarios specific to this project.
- [ ] README includes architecture, setup, sample outputs, limitations and benchmark/evaluation results where applicable.
- [ ] No secrets, private account data or unlicensed raw datasets are committed.
- [ ] External connections, if implemented, are explicitly restricted to the intended read-only or paper/sandbox scope.
