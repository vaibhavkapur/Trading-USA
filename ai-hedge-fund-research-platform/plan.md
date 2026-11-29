# AI Hedge Fund Research Platform — Implementation Plan

**Project 20 of 20 · trading-usa · Status: offline MVP implemented**

## 1. Objective

Build a research operating system for systematic investment teams: hypothesis generation, evidence retrieval, controlled experiments, risk review and research auditability. No autonomous live trading.

**MVP boundary:** One runnable vertical slice, deterministic offline fixtures, documented assumptions and a demonstrable end-to-end workflow. Optional external integrations must not block the MVP.

## 2. Proposed technology stack

Python, FastAPI, LangGraph or typed workflow engine, PostgreSQL/pgvector, DuckDB/Parquet, MLflow, Docker, React optional.

## 3. Architecture

```text
Research brief → orchestrator → filing/data agents → hypothesis registry → isolated experiment runner → independent risk/evaluation agents → human review → immutable research artifacts.
```

### Core domain contracts

- `ResearchTicket`
- `EvidenceArtifact`
- `Hypothesis`
- `ExperimentSpec`
- `RunManifest`
- `RiskReview`
- `DecisionRecord`
- `AgentTrace`

Use typed boundaries, explicit error states, and versioned serialized contracts for persistent or cross-process messages.

## 4. Suggested project layout

```text
ai-hedge-fund-research-platform/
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

- [x] Create research ticket workflow, typed agent interfaces, evidence store and dataset/run manifests; use deterministic fixtures.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 2 — Core domain

- [x] Build financial data and filing agents with provenance, as-of filtering and read-only tools; isolate untrusted retrieved text.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 3 — Integration and behavior

- [x] Implement experiment runner with allowlisted strategy templates or sandboxed code, resource/network limits and reproducible backtests.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 4 — Reliability and controls

- [x] Implement independent validation for leakage, data quality, costs, concentration and drawdown; require human review before marking research accepted.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 5 — Evaluation and release

- [x] Add research dashboard, agent trace/evaluation, experiment comparison and audit export; optional approved paper integration only as later extension.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

## 6. Testing and acceptance criteria

- [x] Unit and property/regression tests for domain invariants: Test injection, fabricated citations, invalid experiments, attempts to access secrets, future data leakage, contradictory agent reviews and workflow recovery; verify every accepted research artifact has evidence and reproducible run metadata.
- [x] Integration test of the complete offline workflow with reproducible expected output.
- [x] Verify failures are observable and recovery or safe rejection is documented; avoid silently substituting fabricated data.
- [x] CI runs formatting, linting, build and automated tests on a clean checkout. External integrations are opt-in and skipped clearly without credentials.
- [x] If performance or model quality is relevant, record baseline, test dataset, hardware/runtime, methodology and measured results; targets are hypotheses until benchmarked.

## 7. Portfolio demonstration

Run a hypothesis from SEC-grounded research through a fixed backtest and independent risk review; show an accepted or rejected decision with complete provenance.

Deliver a short demo command or script, architecture diagram, example output, and a README that describes design trade-offs and what was actually measured. Include limitations instead of claiming institutional deployment or profitability.

## 8. Operational and security baseline

- Default to local simulation, historical replay, read-only APIs or explicitly approved paper/sandbox accounts. Live credentials, real-money execution and regulatory certification are out of scope.
- Run the core demo without external credentials using small, committed synthetic fixtures. Keep API keys in environment variables or a secret manager; provide `.env.example` with placeholders only.
- Pin dependencies and source/schema versions. Use UTC internally, exchange-local calendars where relevant, explicit units and decimal/fixed-point arithmetic for monetary ledgers and order quantities.
- Record data provenance, entitlements, timestamps, seed and configuration; do not redistribute restricted market data. Verify broker access, residency eligibility, market-data fees and endpoint behavior before enabling external adapters.
- Write concise ADRs for significant trade-offs, structured logs and an operator-facing error/recovery guide. Never claim live trading results or production-grade compliance from this prototype.


## 9. Reference documentation

- https://www.sec.gov/search-filings/edgar-application-programming-interfaces
- https://www.quantconnect.com/docs/v2/lean-engine/getting-started
- https://github.com/alpacahq/alpaca-mcp-server

Reference links are starting points; confirm current versions and terms before implementation. The proposed module names, stack, fixtures and acceptance criteria are design choices, not existing functionality.

## 10. Definition of done

- [x] Clean checkout can build and execute the offline demo with documented commands.
- [x] Core tests pass, including adverse/failure scenarios specific to this project.
- [x] README includes architecture, setup, sample outputs, limitations and benchmark/evaluation results where applicable.
- [x] No secrets, private account data or unlicensed raw datasets are committed.
- [x] External connections, if implemented, are explicitly restricted to the intended read-only or paper/sandbox scope.
