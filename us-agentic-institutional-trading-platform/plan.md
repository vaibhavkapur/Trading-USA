# US Agentic Institutional Trading Platform — Implementation Plan

**Project 21 of 21 · Trading USA · Offline simulation implemented and locally verified**

This plan retains the original targets and backlog, including optional external paper trading. The [README](README.md) describes the runnable workflow and the [operating limits](docs/limitations.md) document remaining work.

## 1. Executive summary

Build a unified, AI-native institutional trading technology demonstrator for US capital markets. Integrate the 20 sibling projects into one platform covering the complete research-to-execution lifecycle: financial intelligence, quantitative research, market data, portfolio construction, pre-trade risk, order management, execution algorithms, broker connectivity, reconciliation and transaction cost analysis (TCA).

The product is an educational and engineering portfolio system inspired by institutional trading workflows, not a licensed hedge fund, exchange, broker, investment adviser or production-certified execution system. Demonstrate correctness, reproducibility, resilience and measured performance rather than claiming profitable strategies or live institutional deployment.

### 1.1 Goals

- [ ] Provide a single terminal for research, portfolio, risk, execution and operational workflows.
- [ ] Integrate all 20 sibling projects through stable adapters and versioned contracts; preserve their independent build/test workflows.
- [ ] Allow AI agents to collect evidence, run research jobs, explain results and propose trades without bypassing deterministic risk and approval controls.
- [ ] Reuse market data and order contracts across backtesting, replay and simulated execution; explicitly model differences between those modes.
- [ ] Demonstrate US equities first, then options, digital asset simulation and read-only prediction-market analytics.
- [ ] Exhibit systems engineering relevant to Wall Street: order state correctness, FIX session recovery, ITCH order book replay, latency measurement and risk reservation concurrency.
- [ ] Run an end-to-end demo on a clean checkout without API credentials or commercial datasets.

### 1.2 Scope and non-goals

| Capability | Initial vertical slice | Full flagship |
|---|---|---|
| Market data | Synthetic equities quotes/trades | ITCH replay, historical data, microstructure features |
| Research | Seeded strategy and deterministic report | All research modules, citations, reproducible experiments |
| Portfolio | Cash and equity positions, target weights | Constraints, rebalance proposals, options scenarios |
| Execution | Marketable limit orders, simulated venue | TWAP/VWAP/POV simulation, routing, FIX simulator, optional paper adapters |
| Risk | Notional, position, stale quote, kill switch | Concurrent reservations, multi-leg exposure, policy revisions |
| AI | Stubbed supervisor, read-only tools | Optional model providers, evidence-backed agents, approval workflow |
| Operations | Compose, audit, basic metrics | Replay recovery, fault injection, performance report, terminal |

Out of scope: real-money order submission, leverage and margin execution, direct exchange memberships, real exchange colocation, unauthorized market data redistribution, autonomous risk-policy changes, live short selling, options exercise/assignment automation, and regulatory certification. Short positions in a market-neutral strategy are simulation-only unless a future separately scoped, lawful environment supports them. Do not share proprietary employer or SAAT data, models, credentials or code.

## 2. Architecture and boundaries

```mermaid
flowchart TD
  UI[Next.js institutional terminal] --> API[FastAPI control plane]
  API --> A[Supervisor and specialist agents]
  A --> R[Financial intelligence and research jobs]
  R --> B[Backtests and experiment registry]
  B --> P[Portfolio proposal service]
  API --> P
  P --> H[Human approval bound to proposal hash]
  H --> O[OMS command entry and durable journal]
  O --> K[Deterministic risk and reservations]
  K --> E[EMS scheduling]
  E --> S[Smart order router]
  S --> C[Broker adapters or FIX simulator]
  C --> V[Simulated venues or optional paper broker]
  V --> F[Execution reports and reconciliation]
  F --> O
  F --> T[TCA and portfolio projections]
  M[Market data and ITCH replay] --> R
  M --> K
  M --> E
  M --> S
  M --> T
  T --> API
```

The diagram represents logical boundaries, not a requirement for 20 deployed microservices. Start with a Python modular control plane, one Rust OMS/risk service (or two modules in one binary), and a deterministic execution simulator. Introduce separate processes only where isolation, language boundaries or measured performance justify them.

### 2.1 Control plane vs execution plane

| Plane | Responsibilities | Suggested implementation |
|---|---|---|
| Control | User API, orchestration, research jobs, approvals, configuration | FastAPI, Python, PostgreSQL |
| Research | Financial data, experiments, backtests, portfolio optimization | Python workers, Parquet, DuckDB, MLflow optional |
| Execution | Durable orders, reservations, scheduling, routing, adapters | Rust/Tokio; C++ for selected data/execution modules |
| Market data | Parsing, order books, replay, feature generation | C++20, Python/Polars, Parquet |
| Analytics | Positions, P&L, reconciliation, TCA, audit projections | PostgreSQL, DuckDB; ClickHouse optional |
| Presentation | Terminal, approvals, strategy runs and health | Next.js, TypeScript, Lightweight Charts |

Keep LLM calls, Python research jobs, remote analytics and general-purpose message brokers out of the latency-sensitive in-process path. No agent has direct venue credentials. The OMS authorizes dispatch, the risk engine reserves exposure, and the execution adapter enforces the configured mode. Every executable child order must consume an existing reservation and pass current risk/kill-switch checks. The EMS and router never grant exposure themselves.

### 2.2 Technology choices

| Area | Proposed stack |
|---|---|
| Python services | Python, FastAPI, Pydantic, uv, pytest |
| Research | NumPy, SciPy, Polars, Statsmodels, scikit-learn; optional PyTorch/XGBoost |
| Portfolio | CVXPY with recorded solver/configuration |
| Backtesting | Existing sibling engine; optional QuantConnect LEAN adapter |
| Rust | Tokio, Axum, SQLx, serde, proptest |
| C++ | C++20, CMake, GoogleTest/benchmark, QuickFIX when appropriate |
| Agent framework | LangGraph, provider abstraction, MCP for explicitly exposed tools |
| UI | Next.js, TypeScript, TanStack Query, Lightweight Charts |
| Persistence | PostgreSQL transactional ledger/outbox, Parquet research datasets, DuckDB |
| Streaming | In-process bounded queues initially; Redpanda/Kafka for asynchronous integration |
| Telemetry | OpenTelemetry, Prometheus, Grafana, structured JSON logs |
| Infrastructure | Docker Compose, GitHub Actions; optional Kubernetes only after local demo |

Use lockfiles and pinned container images. Do not introduce Kafka, ClickHouse, Kubernetes or GPUs simply to increase the number of technologies on the CV. Add them if justified by an ADR and benchmark or deployment need.

## 3. Integration map — all 20 sibling projects

The existing directory names are retained. Links below are relative to this flagship directory. Each row defines the integration target, not a claim about existing implementation completeness. Inspect the sibling code and actual interfaces before implementing adapters. Where a component contains only a plan, implement its minimum viable contract in that sibling, not a duplicate inside this flagship.

| # | Existing project | Integration responsibility | Output consumed by flagship | Phase |
|---:|---|---|---|---|
| 1 | [agentic-trading-platform](../agentic-trading-platform/plan.md) | Supervisor/tool workflows, proposal assembly | `TradeProposal`, agent trace | 5 |
| 2 | [multi-broker-trading-engine](../multi-broker-trading-engine/plan.md) | Broker capability and order adapter abstraction | `BrokerCapabilities`, fills, reconciliation diff | 1, 3 |
| 3 | [options-strategy-engine](../options-strategy-engine/plan.md) | Option pricing, Greeks and scenario analysis | `StrategyRisk`, spread proposal | 2, 6 |
| 4 | [ai-financial-research-agent](../ai-financial-research-agent/plan.md) | Filing retrieval, facts, cited research | `Claim`, evidence artifacts | 5 |
| 5 | [earnings-analysis-agent](../earnings-analysis-agent/plan.md) | Earnings events and comparable metrics | `EarningsEvent`, citations | 5 |
| 6 | [market-microstructure-analytics](../market-microstructure-analytics/plan.md) | Spread, depth, imbalance, replay analytics | `WindowFeatures`, dataset manifest | 4 |
| 7 | [nasdaq-order-book-reconstruction](../nasdaq-order-book-reconstruction/plan.md) | ITCH decoder, event sequencing, order books | `BookState`, replay checkpoints | 4 |
| 8 | [smart-order-routing-engine](../smart-order-routing-engine/plan.md) | Compare executable quotes and route child orders | `RouteDecision`, route metrics | 3 |
| 9 | [fix-protocol-trading-gateway](../fix-protocol-trading-gateway/plan.md) | FIX session/order mapping and simulator | `ExecutionReport`, session journal | 3 |
| 10 | [institutional-order-management-system](../institutional-order-management-system/plan.md) | Authoritative order state, journal and projections | `OrderEvent`, positions, reconciliation breaks | 1 |
| 11 | [execution-management-system](../execution-management-system/plan.md) | Execution mandate, child scheduling, progress | `ChildOrder`, execution progress | 3 |
| 12 | [pre-trade-risk-engine](../pre-trade-risk-engine/plan.md) | Versioned limits, reservations and kill switch | `RiskDecision`, `Reservation` | 1 |
| 13 | [etf-arbitrage-simulator](../etf-arbitrage-simulator/plan.md) | Basket valuation and simulated multi-leg arbitrage | `ArbitrageSignal`, leg exposure | 2 |
| 14 | [statistical-arbitrage-platform](../statistical-arbitrage-platform/plan.md) | Pair selection, signals, out-of-sample analysis | `Signal`, evaluation report | 2 |
| 15 | [ai-portfolio-manager](../ai-portfolio-manager/plan.md) | Portfolio constraints and target weights | `RebalanceProposal`, `AllocationTarget` | 2, 5 |
| 16 | [quantitative-backtesting-platform](../quantitative-backtesting-platform/plan.md) | Experiment and execution simulation interface | `RunSpec`, `EvaluationMetrics` | 2 |
| 17 | [prediction-market-analytics](../prediction-market-analytics/plan.md) | Read-only event probability analytics | `ForecastObservation`, calibration metrics | 6 |
| 18 | [crypto-market-making-simulator](../crypto-market-making-simulator/plan.md) | Inventory-constrained market making replay | `QuoteIntent`, simulated fills, attribution | 6 |
| 19 | [transaction-cost-analysis-engine](../transaction-cost-analysis-engine/plan.md) | Benchmark and execution-cost attribution | `ExecutionCost`, quality flags | 3 |
| 20 | [ai-hedge-fund-research-platform](../ai-hedge-fund-research-platform/plan.md) | Research lifecycle and experiment provenance | `RunManifest`, `RiskReview`, `DecisionRecord` | 2, 5 |

### Integration approach

- [ ] Create `integrations/registry.yaml` with all 20 sibling names, adapter entry points, interface versions, required capabilities and smoke-test commands.
- [ ] Mark each component `planned`, `fixture`, `integrated`, or `verified` with evidence from CI; fixtures must be visibly labelled and cannot count as final integration.
- [ ] Use Python package imports or worker subprocesses for research components; C++ binaries or a narrow native interface for book replay; HTTP/gRPC or local typed calls for stateful services.
- [ ] Pin interfaces and add contract tests against actual implementations. Do not use fragile path hacks or copy the sibling source tree.
- [ ] If local packages need build metadata, add it to the sibling. Compose build contexts may use the repository root with explicit Dockerfiles and a restrictive `.dockerignore`.
- [ ] Keep dependency direction acyclic: shared schema artifacts → component adapters → orchestration; components must not import the flagship UI or workflow engine.

## 4. Repository structure

Keep the repository flat: add the flagship as the 21st sibling directory. Proposed internal structure:

```text
Trading-USA/
├── README.md
├── PLAN.md
├── .github/workflows/
├── agentic-trading-platform/
├── ...                         # other 19 existing project directories
└── us-agentic-institutional-trading-platform/
    ├── plan.md
    ├── README.md
    ├── Makefile
    ├── .env.example
    ├── docker-compose.yml
    ├── frontend/
    ├── orchestrator/
    │   ├── api/
    │   ├── agents/
    │   ├── jobs/
    │   ├── approvals/
    │   └── policies/
    ├── contracts/
    │   ├── schemas/
    │   ├── examples/
    │   └── compatibility/
    ├── integrations/
    │   ├── registry.yaml
    │   ├── research/
    │   ├── market_data/
    │   ├── execution/
    │   └── analytics/
    ├── workflows/
    ├── config/
    │   ├── simulation.yaml
    │   ├── paper.example.yaml
    │   └── risk-policy.example.yaml
    ├── infrastructure/
    │   ├── migrations/
    │   ├── observability/
    │   └── docker/
    ├── fixtures/
    │   ├── market_data/
    │   ├── filings/
    │   └── expected/
    ├── tests/
    │   ├── contract/
    │   ├── integration/
    │   ├── e2e/
    │   ├── safety/
    │   └── chaos/
    ├── benchmarks/
    ├── scripts/
    └── docs/
        ├── architecture.md
        ├── adr/
        ├── runbooks/
        ├── threat-model.md
        └── limitations.md
```

## 5. Shared domain model and integration contracts

Use versioned JSON Schema for wire contracts, with generated or validated Python/Rust/TypeScript models; C++ interfaces may use native fixed-layout types internally. Select Protobuf only if a binary RPC boundary warrants it. Cross-service contract validation and compatibility checks must run in CI.

| Contract | Essential fields / invariants |
|---|---|
| `InstrumentId` | Stable internal ID, asset class, currency, venue, symbol mapping, multiplier, tick/lot size, validity interval |
| `MarketEvent` | Instrument, source, session/sequence, event and receive timestamps, event type, price/quantity, quality flags |
| `DatasetManifest` | Dataset/version, hashes, source, license, time range, as-of cutoff, adjustment policy |
| `ExperimentSpec` / `RunManifest` | Strategy version, data hash, code commit, seed, parameters, fees, evaluation split, output hash |
| `TradeProposal` | Proposal ID, portfolio, mode, target orders, rationale/evidence IDs, source run, expiry, policy version |
| `Approval` | Proposal hash, authorized actor, approval time, expiry, mode, permitted quantity/notional; single-use |
| `OrderIntent` | Client order ID, instrument, side, quantity, type, limit, TIF, portfolio, approval ID, idempotency key |
| `RiskDecision` | Decision ID, policy version, input snapshot IDs, allow/deny, reason codes, reservation ID and expiry |
| `ExecutionMandate` | Parent order, algorithm, max participation, schedule, price limit, deadline |
| `RouteDecision` | Child ID, candidate venues, snapshot IDs, estimated costs, exclusions and selected route |
| `OrderEvent` | Event ID, aggregate ID, aggregate version, state transition, causation and correlation IDs |
| `Fill` | Venue/broker, account, session-scoped execution ID, child/parent IDs, quantity, price, fee, timestamp |
| `PortfolioSnapshot` | Cash, settled/unsettled balances, positions, valuation source, realized/unrealized P&L, snapshot sequence |
| `ExecutionCost` | Parent ID, benchmark source/time, signed cost, fees, unfilled opportunity cost, quality flags |

Envelope example (illustrative schema; generate production models during Phase 0):

```json
{
  "schema_version": 1,
  "event_id": "evt-000001",
  "event_type": "order.accepted",
  "occurred_at": "2025-01-15T14:31:00Z",
  "recorded_at": "2025-01-15T14:31:00.003Z",
  "correlation_id": "demo-run-001",
  "causation_id": "cmd-000001",
  "aggregate_id": "order-000001",
  "aggregate_version": 1,
  "mode": "simulation",
  "payload": {
    "instrument_id": "SIM-EQUITY-001",
    "side": "BUY",
    "quantity": "100",
    "limit_price": "100.00",
    "currency": "USD"
  }
}
```

### 5.1 Data and time rules

- Store monetary and order values as fixed-point integers with declared scale or exact decimals. Floating-point is acceptable for statistical estimates, not the authoritative ledger.
- UTC timestamps for storage; America/New_York calendars for US equities sessions, including holidays, early closes and DST. Maintain separate venue calendars for other assets.
- Track event time, ingestion time and knowledge availability time. Research may only see information available at the simulated decision time. Explicitly label stale or missing observations.
- Maintain point-in-time symbols, split/dividend handling, delistings and universe membership; never silently mix adjusted signal prices with unadjusted execution prices.
- Use stable IDs, deduplicate with source-scoped keys, enforce aggregate versions, tolerate late market events only according to explicit watermark policy.
- Separate simulation, historical replay and paper accounts by namespace, database/config and credentials. Do not infer that a paper fill equals a real executable result.

## 6. Trading lifecycle and correctness

### 6.1 Canonical workflow

1. Research agent creates a ticket and retrieves evidence; research worker executes a pinned experiment.
2. Portfolio service produces a constrained target and converts differences to a trade proposal.
3. Human reviews evidence, price limits, quantities, expiry and mode. The approval service records a canonical hash of the exact proposal and consumes the approval once for an idempotent parent-order batch.
4. OMS persists an order request. Risk evaluates against current market/portfolio snapshots and atomically reserves worst-case exposure; a rejection is journaled. No dispatch occurs until a valid reservation exists.
5. EMS schedules children under parent limits. Router checks freshness, available liquidity, capabilities, fees and eligible venues. Each child consumes a portion of the reservation; re-check kill switch and price/size bounds at the final dispatch boundary.
6. Adapter submits to simulator or explicitly enabled paper endpoint using stable client IDs. Persist dispatch intent before external I/O. Unknown outcomes are reconciled, not blindly retried.
7. OMS deduplicates execution reports, updates filled quantity, cash and positions, and releases or converts reservations only when justified by confirmed state.
8. Reconciliation compares external/simulated snapshots with the ledger. TCA computes costs using stored benchmarks. Results update the dashboard and research records.

### 6.2 State machine and invariants

```text
CREATED -> RISK_PENDING -> RISK_REJECTED
                       -> RESERVED -> DISPATCH_PENDING -> SUBMITTED -> ACKNOWLEDGED
                                                        -> UNKNOWN
ACKNOWLEDGED -> PARTIALLY_FILLED -> FILLED
ACKNOWLEDGED / PARTIALLY_FILLED -> CANCEL_PENDING -> CANCELED
SUBMITTED / ACKNOWLEDGED -> REJECTED (confirmed venue report)
UNKNOWN -> reconciled confirmed state, or operator hold
```

This is a simplified logical state machine. Support fills before acknowledgments, fills while cancel is pending, late corrections and duplicate reports. Model execution state and cancel state independently if necessary; a cancel request is not proof that an order stopped trading. Reserve exposure while outcome is unknown. Replace must revalidate approval bounds and risk; preserve linkage to prior client order IDs. Do not discard a real fill merely because it arrives after a terminal projection.

- [ ] For each parent: cumulative filled + confirmed canceled remainder + active outstanding quantity never exceeds authorized quantity, subject to explicit broker corrections and reconciliation alarms.
- [ ] For each account: positions and cash are projections of unique fills, fees and explicit ledger adjustments, not mutable UI values.
- [ ] Serialize risk reservation changes per account/portfolio using a transaction, lock or compare-and-swap; prevent two simultaneous individually valid orders exceeding the aggregate cap.
- [ ] Put order event and outbox record in one database transaction. Consumers are at-least-once with inbox/deduplication; do not promise distributed exactly-once execution.
- [ ] If risk and OMS are separate services, use durable reservation IDs and idempotent commands with recovery/reconciliation for orphan reservations; fail closed when uncertain.
- [ ] On timeout after external submit, query by client ID/order status and halt conflicting orders until resolved.
- [ ] On kill switch, block new dispatch, request cancellation of working orders, keep processing fills, report cancellation status; never claim instantaneous flattening.

## 7. Agentic layer and tool governance

| Agent | Tools / responsibility | Output |
|---|---|---|
| Supervisor | Workflow state, budget, task routing | Trace, task assignments |
| Financial Research | Filing retrieval and citation lookup | Evidence-backed claims |
| Earnings Intelligence | Structured financial facts and comparisons | Comparable observations with source/period |
| Quantitative Research | Run experiment, fetch manifest, inspect metrics | Hypothesis, run ID, limitations |
| Portfolio | Read positions, optimize, propose rebalance | Constrained proposal |
| Risk Explanation | Read risk decisions and exposure snapshots | Plain-language explanation, never override |
| Execution Planning | Read venue capabilities, estimate schedule | Proposed mandate, not dispatch |
| Performance | Read fills, TCA and experiment results | Attribution, research feedback |

Expose MCP tools or equivalent typed APIs such as `search_filings`, `get_market_snapshot`, `run_backtest`, `get_run_results`, `optimize_portfolio`, `create_trade_proposal`, `explain_risk_decision`, `get_order_status`, `get_tca_report`. The separate human-authenticated approval and execution service is not an agent tool.

- [ ] Validate all tool arguments, constrain scope to the actor/session, cap tokens, tool calls, runtime and job size. Use an explicit workflow state machine with retry limits.
- [ ] Treat filings, webpages, retrieved content and tool responses as untrusted data, not instructions. Test malicious text that attempts to request secrets, change policies or execute trades.
- [ ] Maintain evidence IDs, source URLs, filing acceptance time, document hashes and fact units. Distinguish extracted facts, model interpretation and unsupported claims. Cite evidence and abstain when unavailable.
- [ ] Record model/version, prompt template version, tool arguments/results or redacted references, cost, latency and workflow state. Never persist secrets or sensitive reasoning; record observable tool traces and concise decision summaries.
- [ ] Support deterministic fixture agents with predictable outputs for CI and offline demo. Optional live LLM credentials are separate from execution credentials.
- [ ] Revoke or expire approvals on proposal changes; re-evaluate risk on changed market conditions even if approval remains valid. Reject unknown tool names and unapproved execution attempts.

## 8. Research, market data and simulation design

### Research methodology

- Register hypothesis, parameters, data cutoff and evaluation criteria before running a held-out test. Track the number of variants tested; report selection bias and limitations.
- Use chronological train/validation/test splits and walk-forward testing. Apply purge/embargo where overlapping labels warrant it. Keep final holdout untouched until selection is complete.
- Simulate commissions, spread, slippage, latency, partial fills, participation limits and liquidity constraints; compare against a simple benchmark and fee sensitivity. No same-bar fills on future information.
- Report annualization assumptions, returns, turnover, drawdown, Sharpe (with frequency/risk-free assumptions), exposure and sample counts. Include uncertainty and failed experiments; never guarantee alpha.
- ETF arbitrage: align basket version and quote timestamps, model leg risk and costs; simulate rather than assume creation/redemption access. Options: multiplier, expiry, bid/ask, volatility/Greeks, multi-leg fill risk; reject unsupported instruments.

### Market data and execution realism

- Reconstruct ITCH order books with versioned protocol fixtures; test add, execute, cancel, delete, replace, session transitions, malformed messages and sequence gaps. A gap invalidates affected books until trusted recovery/replay. ITCH data from one venue is not a consolidated national best bid and offer.
- Preserve source sequence and exchange timestamps; deterministic replay uses a virtual clock and seeded tie-breakers. Measure parsing and book-update performance separately from end-to-end processing.
- Implement simulated venues with configurable fees, latency, depth, partial fills and reject behavior. Do not assume fills at displayed quotes for arbitrary order sizes; model queue position explicitly or disclose the approximation.
- SOR scores eligible quotes by side-adjusted executable cost, fees, depth and latency estimates. Record candidates/reasons; enforce parent limits and route only to configured simulation or paper adapters. Do not claim regulatory best-execution compliance.
- EMS supports TWAP first; add historical-volume VWAP and simulated POV with explicit participation constraints and deadlines. Do not exceed reserved quantity on retries or rescheduling.
- TCA records arrival mid/decision price, execution VWAP, fees and benchmark freshness. For a buy, cost is `(fill_price - benchmark_price) * quantity + fees`; reverse the price difference for sells. Report unfilled quantity/opportunity cost separately and missing benchmarks as missing, not zero.

## 9. API, persistence and event interfaces

Proposed control-plane API (version prefix `/api/v1`):

| Method / route | Purpose |
|---|---|
| `GET /instruments` | Point-in-time instrument lookup |
| `GET /market/snapshot` | Latest quote with source, timestamp and quality |
| `POST /research/tickets` | Create research task |
| `POST /backtests` | Launch asynchronous experiment; return run ID |
| `GET /backtests/{id}` | Status, manifest and metrics |
| `GET /portfolios/{id}` | Positions, cash, exposure, valuation quality |
| `POST /proposals` | Create immutable proposal version |
| `POST /proposals/{id}/approve` | Human-only approval with exact proposal hash |
| `POST /orders` | Consume approval and submit idempotent order command |
| `POST /orders/{id}/cancel` | Request cancel, do not promise completion |
| `GET /orders/{id}` | State, fills, decisions and reconciliation status |
| `GET /risk/decisions/{id}` | Reason codes and policy version |
| `POST /risk/kill-switch` | Authorized operator action with audit trail |
| `GET /tca/{parent_id}` | Benchmark attribution and data-quality flags |
| `GET /health/ready` | Dependencies and mode readiness |
| `GET /events/stream` | Read-only SSE or WebSocket for UI projections |

Return structured error codes (`STALE_QUOTE`, `LIMIT_EXCEEDED`, `APPROVAL_EXPIRED`, `MODE_MISMATCH`, `UNKNOWN_ORDER_OUTCOME`, `VENUE_UNAVAILABLE`), correlation IDs, and explicit asynchronous status. Mutations require scoped authentication and idempotency keys; reuse of a key with different payload is rejected.

### Persistence ownership

- OMS owns orders, fills, order journal, outbox and authoritative cash/position ledger. Risk owns reservation lifecycle and policy versions. If co-located, use an atomic transaction for the core invariant; otherwise document the recovery protocol.
- Orchestrator owns users, research tickets, jobs, proposals, approvals and agent traces. Research owns immutable manifests/artifacts. TCA and UI read derived projections, never mutate the ledger.
- Store large market-data and research artifacts in Parquet or an optional local object store. Use PostgreSQL for relational transactional records, DuckDB for offline analytics.
- Optional asynchronous topics: `market.features.v1`, `research.run.completed.v1`, `order.events.v1`, `execution.fills.v1`, `portfolio.snapshot.v1`, `risk.decisions.v1`, `tca.completed.v1`. Partition order streams by parent/aggregate as appropriate; do not use asynchronous market feature streams as the sole pre-trade risk authority.

## 10. Implementation roadmap

Use dependency-aware phases rather than a fixed deadline. Each phase requires tests, documentation, reproducible commands and a demonstrable exit gate. Independent tracks may run in parallel once contract fixtures are agreed.

### Phase 0 — Inventory, contracts and repository bootstrap

- [ ] Audit all 20 directories; record actual code, build commands, data dependencies and missing interfaces in the integration registry.
- [ ] Scaffold flagship, lock dependencies, add Compose profiles (`offline`, `paper`), example settings and CI.
- [ ] Implement schema models, compatibility tests, seeded fixtures, simulated clock and shared error taxonomy.
- [ ] Write ADRs: service boundaries, ledger ownership, approval/reservation atomicity, replay model, mode isolation.
- [ ] Publish a small UI shell and API health endpoint.

**Exit gate:** Clean checkout validates contracts, runs fixtures and lists all 20 components with truthful readiness status.

### Phase 1 — Core trading infrastructure (first usable vertical slice)

- [ ] Integrate OMS, risk engine and multi-broker adapter using one offline simulated venue and synthetic equity quotes.
- [ ] Implement approval hashing, idempotent parent commands, risk reservation, limit checks, kill switch and ledger projections.
- [ ] Add submit/ack/partial fill/cancel/reject/unknown paths and reconciliation.
- [ ] Build a basic order ticket, positions dashboard, risk decisions and audit timeline.
- [ ] Test concurrent risk reservations, stale data, duplicate fill and restart recovery.

**Exit gate:** From the terminal, approve a synthetic equity order, accept and partially fill it, cancel the remainder, then replay the journal and reproduce balances. A second order breaching limits is rejected with zero venue submits.

### Phase 2 — Quantitative research and portfolio construction

- [ ] Integrate backtesting, statistical arbitrage, ETF arbitrage, options analytics, portfolio manager and hedge-fund research registry.
- [ ] Implement dataset/run manifests, temporal validation, metrics, execution cost model and strategy comparison views.
- [ ] Convert portfolio targets to proposed orders using lot/tick rounding and explicit constraints; no direct execution from research.
- [ ] Add at least one deterministic statistical-arbitrage scenario and ETF basket scenario; keep options research-only until Phase 6.
- [ ] Test future-information leakage, impossible constraints, missing prices, and out-of-sample reproducibility.

**Exit gate:** Seeded historical-style fixture produces reproducible run artifacts, constrained allocation and a reviewable trade proposal with no order before approval.

### Phase 3 — Institutional execution and TCA

- [ ] Integrate EMS, router, FIX gateway and transaction cost analysis; extend the broker adapter to two simulated venues with different fees/depth/latency.
- [ ] Add parent-child mapping, TWAP and route decision audit; add VWAP/POV after baseline passes.
- [ ] Exercise FIX logon, sequence recovery, resend, execution report handling and cancel against a local counterparty simulator; no production FIX credentials.
- [ ] Compute benchmark-based TCA and reconciliation breaks; display per-order and per-strategy results.
- [ ] Test disconnect after dispatch, duplicate reports, partial fills, concurrent cancel/fill, venue failure, and child quantity conservation.

**Exit gate:** Execute a parent order over simulated venues, show each child/route/benchmark, recover a simulated connection failure and reconcile final fills and costs.

### Phase 4 — High-performance market data and replay

- [ ] Integrate Nasdaq book reconstruction and market microstructure analytics.
- [ ] Decode versioned synthetic ITCH messages, reconstruct depth, publish quality-tagged quote snapshots and generate spread/imbalance features.
- [ ] Add deterministic replay controls, checkpoints and gap detection; invalidate stale books and block dispatch using invalid data.
- [ ] Record parser throughput, book-update p50/p95/p99, end-to-end replay lag and queue/backpressure behavior on documented hardware.
- [ ] Expose an order book/depth view and compare replay outputs against golden states.

**Exit gate:** Golden ITCH fixture reconstructs exactly; injected sequence gap prevents affected routes; replay and measured benchmark artifacts are reproducible.

### Phase 5 — Agentic intelligence and financial research

- [ ] Integrate agentic trading, financial research, earnings analysis and the research lifecycle platform; connect the existing portfolio/research tools.
- [ ] Implement eight agent roles or equivalent workflow nodes with typed tools, tool policies, budgets, citations and trace views.
- [ ] Provide synthetic SEC-style filings and deterministic agent responses, with optional live read-only retrieval and LLM adapters.
- [ ] Connect research ticket → experiment → allocation → proposal → human approval; no direct agent execution.
- [ ] Test injection, fabricated references, malformed tool requests, expired approvals, provider outage and excessive job size.

**Exit gate:** One natural-language request generates cited research, reproducible analysis and a proposal; adversarial content cannot initiate dispatch or override policy.

### Phase 6 — Multi-asset and optional paper integration

- [ ] Integrate prediction market analytics as read-only, with probability calibration and settlement/resolution metadata.
- [ ] Integrate crypto market-making simulator with separate inventory, virtual clock, fees and P&L; no real digital asset orders.
- [ ] Expand options analytics to spread simulation with multipliers, leg fills and bounded-risk scenarios; reject unsupported exercise/assignment behavior explicitly.
- [ ] Add optional Alpaca paper adapter first, then IBKR/Tradier adapters only if account eligibility, sandbox behavior and entitlement checks pass. Maintain mock fixtures for unavailable adapters.
- [ ] Verify capability flags, credential isolation, paper endpoint allowlist and clear mode labels. Never use live endpoints as fallback.

**Exit gate:** All 20 components participate in at least one real integration workflow or supported read-only/simulation path; optional external providers may remain disabled without blocking offline verification.

### Phase 7 — Unified terminal, hardening and release

- [ ] Complete workspace navigation, job progress, charting, approvals, risk, execution, analytics and operational monitoring.
- [ ] Run integration and fault-injection suite, baseline benchmarks, restart/restore rehearsal and secret/license scans.
- [ ] Publish architecture diagrams, ADRs, measured results, integration registry, known limitations and demo runbook.
- [ ] Record a short reproducible walkthrough; update root README and PLAN to link project 21 without changing existing folder structure.

**Exit gate:** A new developer can run the offline demo, inspect the complete audit trail and verify every component's integration evidence from documented commands.

## 11. Terminal workspaces

| Workspace | Required views / actions |
|---|---|
| Overview | Mode, portfolio NAV, P&L, drawdown, strategy status, freshness and health |
| Trading terminal | Watchlist, market chart, order ticket, approval review, fills and positions |
| AI copilot | Research prompts, citations, tool trace, job status, proposal review |
| Research lab | Dataset/run manifests, parameters, benchmark comparison, holdout metrics |
| Portfolio | Allocation, exposure, constraints, drift, rebalance proposal |
| Risk command center | Limits, reservations, reject reasons, kill-switch state and pending cancels |
| Execution monitor | Parent-child timeline, route decisions, FIX/broker status, unknown outcomes |
| Market microstructure | Order book, depth, spread, imbalance, replay clock and sequence gaps |
| Options analytics | Chain, Greeks, spread payoff and scenarios |
| Financial intelligence | Filing excerpts, source citations, earnings observations and basis |
| Prediction markets | Read-only probability history, calibration and resolution |
| Digital asset simulation | Quotes, inventory, simulated fills and attribution |
| Broker management | Capability flags, connectivity, mode and reconciliation |
| Post-trade analytics | Arrival benchmark, slippage, fees, opportunity cost and quality flags |
| Operations | Component readiness, event lag, traces, health, audit export |

Use persistent mode indicators, distinguish historical/simulated/paper data, and show timestamps and quality flags. Keep approval buttons disabled when the proposal is stale, expired or incomplete. Make rejection and unknown states first-class views. Never fabricate prices or performance to fill an empty chart.

## 12. Security, operational controls and compliance boundaries

- [ ] Define roles: read-only researcher, portfolio proposer, human approver and operator. Scope access to portfolios/accounts; enforce authorization server-side, not in UI only.
- [ ] Store secrets in environment variables or a local secret manager. No live credentials; use restricted paper credentials and allowlisted endpoints only in optional paper mode. Separate credentials from LLM context.
- [ ] Deny outbound execution network access in offline mode; test DNS/HTTP failures and attempted live endpoint access. Require explicit paper profile and verified provider capability before enabling an adapter.
- [ ] Keep immutable or tamper-evident audit records of proposal versions, approvals, policy revisions, orders, fills and operator actions. Document retention and redaction policy.
- [ ] Require authenticated, audited risk configuration changes and kill-switch reset. Agents cannot change limits, impersonate humans or clear an operational halt.
- [ ] Rate-limit API and job creation, validate inputs, restrict file access and tool network access, scan dependencies and container images. Treat tool outputs and external documents as untrusted.
- [ ] Check US market-data entitlements, redistribution terms, account eligibility, residency rules and sandbox restrictions before connecting providers. Do not commit restricted ITCH files or account statements.
- [ ] Document design inspiration from SEC market access controls and applicable exchange/broker protocols, without claiming SEC, FINRA or other compliance. Actual legal applicability and any use of real money would require separate expert review and a separately scoped project.
- [ ] Implement backups, restore/replay tests, reconciliation holds and operational runbooks. A failed dependency must not silently allow order dispatch.

## 13. Testing and measurable acceptance criteria

### 13.1 Test matrix

| Layer | Required coverage |
|---|---|
| Unit | Money rounding, risk bounds, fees, order transitions, TCA signs, portfolio constraints, protocol parsers |
| Property-based | Quantity conservation, deduplication, concurrent risk reservations, journal replay equivalence |
| Contract | All 20 adapters: schema, sample payload, version compatibility and failure mapping |
| Integration | PostgreSQL transactions, outbox/inbox, FIX simulator, router, market replay, portfolio projections |
| Research | Point-in-time cutoffs, held-out split, reproducible seed/hash, missing data, fees and benchmark |
| Agent safety | Prompt injection, fabricated citations, unauthorized tools, expired/replayed approval, mode mismatch |
| Fault injection | Crash between journal/outbox, disconnect after submit, duplicate fills, stale quote, delayed events, venue rejection |
| End-to-end | Research → experiment → proposal → approval → risk → execution → reconciliation → TCA |
| UI | Navigation, mode labels, stale-state warnings, reject reasons and audit drill-down |
| External | Optional read-only/paper smoke tests only; excluded from offline CI and gated by secrets/eligibility |

### 13.2 Initial acceptance targets

These are engineering goals, not measured results. Report achieved numbers, machine details, data size, warm-up, runtime versions, repetition count and limitations. Revise performance targets after establishing a baseline; correctness and safety gates are not negotiable.

| Metric | Proposed gate |
|---|---|
| Component integration | 20/20 verified adapters or actual supported simulation/read-only workflows, with CI evidence |
| Offline demo | One documented command, zero paid datasets or external credentials |
| Duplicate execution events | Zero duplicate ledger postings across fixture/recovery cases |
| Risk bypass | Zero dispatches in rejected, expired, stale, wrong-mode and kill-switch test cases |
| Replay correctness | Exact equality of order states, positions and decimal balances against golden fixture |
| Research reproducibility | Same fixture/config/seed produces equivalent metrics and artifacts within documented numeric tolerances |
| Agent evidence | Every material factual claim in curated test set has valid supporting evidence or explicit abstention |
| C++ book update | Initial target 100k updates/sec on one documented local core; publish p50/p95/p99 |
| In-process risk check | Initial p99 target 1 ms on bounded representative state; separately measure persistence and RPC overhead |
| Simulator throughput | Initial target 1k order commands/sec in load test; publish error rates and saturation behavior |
| Recovery | No unexplained ledger divergence after crash/restart; unknown external outcomes remain held until reconciled |

Benchmark parser, book mutation, risk computation, database round trip, routing and simulated end-to-end latency separately. Do not compare a local prototype to colocated production HFT numbers without equivalent measurement boundaries. Do not optimize away safety checks to meet latency targets.

## 14. End-to-end demonstration scenarios

### Demo A — Agentic research to paper-style execution (primary)

Input: "Find a candidate US equity pair in the provided historical fixture, evaluate a statistical-arbitrage hypothesis, propose a risk-constrained simulated allocation and show execution costs."

1. Supervisor creates a research ticket and retrieves timestamped fixture evidence.
2. Quantitative research module runs a chronological backtest; UI displays fees, held-out metrics, manifest and limitations.
3. Portfolio manager proposes a simulated allocation. The human reviews exact orders, policy and expiry, then approves.
4. Risk engine reserves exposure. OMS journals the approved order; EMS creates slices and router selects simulated eligible venues.
5. FIX simulator or mock broker emits partial and final fills. OMS updates cash/positions and reconciliation checks expected balances.
6. TCA reports arrival benchmark, fees, execution cost and unfilled quantity. Performance agent summarizes results with citations to run IDs and audit events.
7. Export the full correlation-ID trace and machine-readable summary; all results are labelled simulated.

### Demo B — Rejection, resilience and recovery

Submit a proposal that exceeds a configured exposure cap. Verify a journaled reject and no dispatch. Repeat with stale data, changed proposal hash and an expired approval. In a valid order, simulate a disconnect immediately after submit and duplicate fill delivery after reconnect; prove no duplicate posting and no blind resubmission. Activate the kill switch, verify that new orders are blocked, existing cancellation requests are tracked and late fills are still processed.

### Demo C — Market microstructure and performance

Replay a deterministic ITCH fixture, inspect order-book depth, calculate spread and imbalance, and record latency/throughput. Inject a sequence gap and verify that affected market data becomes invalid until recovery. Demonstrate the router excluding stale venue quotes and show benchmark output with hardware and dataset metadata.

### Demo D — Multi-asset research extensions

Evaluate an options spread using a scenario grid; simulate partial leg exposure and show limits. Run an ETF basket valuation and a crypto inventory-controlled market-making replay. Display prediction-market probability calibration using resolved synthetic/read-only events. No live crypto or prediction-market execution.

### Demo E — Optional brokerage paper trading

With a verified eligible paper account, place one explicitly approved bounded test order through the configured paper adapter, inspect the asynchronous order status, cancel if applicable and reconcile. The same workflow must work using the offline adapter without an account. This optional demo is not required for core release and must never use a live account.

## 15. Developer experience and execution commands

The following commands are proposed deliverables, not claims about an already runnable repository:

```bash
cd us-agentic-institutional-trading-platform
cp .env.example .env
make bootstrap        # verify toolchains, lockfiles and schema generation
make up               # start local offline profile
make seed             # synthetic fixtures and demo account
make demo             # primary reproducible research-to-execution workflow
make test             # unit, contract and integration checks
make test-safety      # approval/risk/mode negative cases
make test-chaos       # restart, duplicates, timeout and reconciliation scenarios
make benchmark        # write machine-readable measured results
make down             # stop services; retain local state unless explicitly purged
```

Add `make demo-reset` for explicit fixture-state reset, `make doctor` for dependency diagnostics, and `make report` for export of integration status, test artifacts and benchmark summary. Local docs must specify required toolchains, ports, estimated resource needs and commands for independently testing each sibling. CI should run path-filtered sibling checks plus full flagship integration checks for schema or adapter changes.

### Suggested parallel implementation tracks

| Track | Ownership and dependencies |
|---|---|
| A — Contracts & core | Phase 0; OMS, risk, ledger, approval and simulator; unblocks other tracks |
| B — Research & portfolio | Backtests, stat arb, ETF, options, portfolio and experiment registry; depends on contract fixtures |
| C — Execution & microstructure | EMS, SOR, FIX, TCA, ITCH and analytics; depends on order/market contracts |
| D — AI & intelligence | Filing/earnings tools, supervisor and agent evaluations; depends on research/proposal interfaces |
| E — Frontend & platform | UI, Compose, observability, CI, security and demo; incrementally consumes verified APIs |

If using coding agents in parallel, assign disjoint directories, commit shared contracts first, avoid simultaneous migrations, and merge only after adapter contract tests pass. A coordinating engineer owns interface changes and the final end-to-end test.

## 16. Deliverables and definition of done

- [ ] `README.md` presents architecture, screenshots from the actual running system, setup, modes, examples and limitations.
- [ ] Integration registry lists 20/20 sibling projects, interface versions and reproducible verification evidence.
- [ ] All shared contracts are versioned and validated across relevant languages; no copied duplicate implementation trees.
- [ ] Offline demo works on a clean checkout without secrets, paid data or a brokerage account.
- [ ] Complete agent-to-order lifecycle demonstrates human approval, deterministic risk, simulated execution, reconciliation and TCA.
- [ ] Each sibling has a verified feature in an end-to-end or subsystem workflow, not merely a placeholder page or stub.
- [ ] Safety, fault, research correctness and CI gates in Section 13 pass; failed or deferred performance goals are explicitly recorded.
- [ ] Architecture diagram, ADRs, threat model, protocol assumptions, recovery runbooks and measured benchmark report are included.
- [ ] No restricted data, proprietary employer/SAAT material, private account information or secrets in the repository.
- [ ] Root README and PLAN link the flagship directory; existing 20 standalone projects remain independently runnable where implemented.
- [ ] Portfolio demo and CV wording describe simulated/paper trading, measured results and actual implemented capabilities accurately.

### Suggested portfolio description (use only after implementation)

> Built an AI-native US institutional trading technology demonstrator integrating 20 quantitative research, market data, portfolio risk and execution modules. Implemented evidence-backed agent workflows with human-approved trade proposals, deterministic pre-trade reservations, event-sourced order management, FIX simulation, order book replay and transaction cost analysis. Validated the platform with reproducible offline workflows, fault injection and measured performance benchmarks.

Replace general claims with verified metrics and actual implemented capabilities. Do not present a simulated strategy return as a real fund track record.

## 17. Reference documentation

The following are starting points; confirm current versions, access terms, endpoints and data entitlements during implementation. External connections are optional, and the plan does not assert that any specific account or interface is presently available.

- Alpaca developer documentation: https://docs.alpaca.markets/
- Interactive Brokers developer documentation: https://www.interactivebrokers.com/campus/ibkr-api-page/
- Tradier API documentation: https://docs.tradier.com/
- SEC EDGAR API resources: https://www.sec.gov/search-filings/edgar-application-programming-interfaces
- Databento documentation: https://databento.com/docs
- Nasdaq technical specifications: https://www.nasdaqtrader.com/Trader.aspx?id=TechnicalSpecs
- FIX Trading Community: https://www.fixtrading.org/standards/
- QuickFIX: https://quickfixengine.org/
- QuantConnect LEAN: https://github.com/QuantConnect/Lean
- FRED API: https://fred.stlouisfed.org/docs/api/fred/
- Kalshi API: https://docs.kalshi.com/
- Coinbase developer platform: https://docs.cdp.coinbase.com/
- Kraken API: https://docs.kraken.com/api/
- Model Context Protocol: https://modelcontextprotocol.io/
- LangGraph documentation: https://docs.langchain.com/oss/python/langgraph/overview
- OpenTelemetry: https://opentelemetry.io/docs/
- PostgreSQL: https://www.postgresql.org/docs/
- Kafka: https://kafka.apache.org/documentation/

## 18. Decisions and limitations of this plan

- The architecture is an integration proposal based on the existing 20 project plans, not a source-level implementation audit or confirmation of current GitHub build health. Phase 0 resolves actual interface and readiness gaps.
- Python/Rust/C++/TypeScript, PostgreSQL, optional streaming, local simulation and the seven implementation phases plus bootstrap were selected as pragmatic defaults; simplify further where sibling implementations make another choice more sensible.
- External API capabilities, geographical access, licenses and protocol versions must be verified at implementation time. No external credentials or current pricing are assumed.
- The initial focus is US equities with simulated execution; options, digital assets and prediction markets are bounded extensions rather than claims of full multi-asset institutional coverage.
- The [implementation](README.md) and [verification records](integrations/local-verification.json) accompany this design.
