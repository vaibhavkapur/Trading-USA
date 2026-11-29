# Agentic Trading Platform — Implementation Plan

**Project 01 of 20 · trading-usa · Status: implemented and locally verified**

## 1. Objective

Build an auditable natural-language interface for researching US equities, creating trade proposals and submitting explicitly approved paper orders. Separate probabilistic reasoning from deterministic execution.

**MVP boundary:** One runnable vertical slice, deterministic offline fixtures, documented assumptions and a demonstrable end-to-end workflow. Optional external integrations must not block the MVP.

## 2. Proposed technology stack

Python, FastAPI, Pydantic, MCP client, official Alpaca MCP server, PostgreSQL, React (optional), pytest.

## 3. Architecture

```text
User → agent orchestrator → read-only MCP tools → typed proposal → policy engine → approval → restricted paper execution adapter → reconciliation/audit. The agent never receives unrestricted execution credentials.
```

### Core domain contracts

- `ResearchRequest`
- `Evidence`
- `TradeProposal(symbol, side, qty, limit, expiry, rationale)`
- `RiskDecision`
- `Approval(proposal_hash, expiry)`
- `ExecutionEvent`

Use typed boundaries, explicit error states, and versioned serialized contracts for persistent or cross-process messages.

## 4. Suggested project layout

```text
agentic-trading-platform/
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

- [x] Bootstrap a replayable tool registry and mock MCP server; implement tool discovery and explicit read-only allowlist.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 2 — Core domain

- [x] Connect Alpaca MCP for quotes, positions, account snapshots; label stale or unavailable data.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 3 — Integration and behavior

- [x] Build structured proposal generation, schema validation, deterministic exposure and order-size checks; bind approval to proposal hash.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 4 — Reliability and controls

- [x] Implement paper order adapter with idempotency, timeout recovery, order status reconciliation and emergency disable switch.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

### Phase 5 — Evaluation and release

- [x] Add conversation history, trace viewer, red-team evaluation harness and a scripted end-to-end demo.
- [x] Add focused tests and commit a working increment.
- [x] Update the README with commands, assumptions and known limitations.

## 6. Testing and acceptance criteria

- [x] Unit and property/regression tests for domain invariants: Reject injection in news/tool outputs, unknown symbols, stale quotes, missing approvals and modified proposals; test duplicated requests and ambiguous submit outcomes; target 100% rejection of prohibited test cases.
- [x] Integration test of the complete offline workflow with reproducible expected output.
- [x] Verify failures are observable and recovery or safe rejection is documented; avoid silently substituting fabricated data.
- [x] CI runs formatting, linting, build and automated tests on a clean checkout. External integrations are opt-in and skipped clearly without credentials.
- [x] If performance or model quality is relevant, record baseline, test dataset, hardware/runtime, methodology and measured results; targets are hypotheses until benchmarked.

## 7. Portfolio demonstration

Ask for research on a fixture ticker, inspect citations and proposal, approve a limit order, show paper fill and audit trace; demonstrate a blocked oversized order.

Deliver a short demo command or script, architecture diagram, example output, and a README that describes design trade-offs and what was actually measured. Include limitations instead of claiming institutional deployment or profitability.

## 8. Operational and security baseline

- Default to local simulation, historical replay, read-only APIs or explicitly approved paper/sandbox accounts. Live credentials, real-money execution and regulatory certification are out of scope.
- Run the core demo without external credentials using small, committed synthetic fixtures. Keep API keys in environment variables or a secret manager; provide `.env.example` with placeholders only.
- Pin dependencies and source/schema versions. Use UTC internally, exchange-local calendars where relevant, explicit units and decimal/fixed-point arithmetic for monetary ledgers and order quantities.
- Record data provenance, entitlements, timestamps, seed and configuration; do not redistribute restricted market data. Verify broker access, residency eligibility, market-data fees and endpoint behavior before enabling external adapters.
- Write concise ADRs for significant trade-offs, structured logs and an operator-facing error/recovery guide. Never claim live trading results or production-grade compliance from this prototype.


## 9. Reference documentation

- https://github.com/alpacahq/alpaca-mcp-server
- https://docs.alpaca.markets/

Reference links are starting points; confirm current versions and terms before implementation. The proposed module names, stack, fixtures and acceptance criteria are design choices, not existing functionality.

## 10. Definition of done

- [x] Clean checkout can build and execute the offline demo with documented commands.
- [x] Core tests pass, including adverse/failure scenarios specific to this project.
- [x] README includes architecture, setup, sample outputs, limitations and benchmark/evaluation results where applicable.
- [x] No secrets, private account data or unlicensed raw datasets are committed.
- [x] External connections, if implemented, are explicitly restricted to the intended read-only or paper/sandbox scope.

## Verification record

The independent project includes five implementation milestones in local Git history. The offline workflow uses FastAPI, Pydantic and SQLite. The optional official Alpaca MCP adapter was checked with local server discovery and mocked provider responses. The credentialed paper-read smoke test is opt-in. CI is configured for GitHub Actions and its checks were exercised locally. See [README.md](README.md) for setup, measured evaluations and limitations.
