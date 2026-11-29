# Operations and design decisions

## Recover a submission or cancellation

1. Read the order with `GET /v1/orders/{id}`. Its intent, assigned broker, last confirmed report, fills and current uncertainty are persisted. Look up the sequence of commands and reports in `GET /v1/events`.
2. A `queued` command survived before dispatch. `POST /v1/outbox/drain` sends queued entries in sequence. An operator can also repeat an identical submission to dispatch its queued command. A rate-limit response may leave later entries queued.
3. An `uncertain` order has a durable claim. The broker may already have accepted it. Call `POST /v1/orders/{id}/reconcile`. The adapter queries that broker with the original client ID. A successful report completes the claim and appends only newly observed execution value and shares.
4. If lookup returns 503, keep the ID and assigned broker. Inspect the latest `reconciliation_failed` event. Check connectivity, account identity and broker order history. A missing order just after submit may reflect delayed visibility. Retry the read when the broker is available. An unresolved order requires operator investigation. Generating a new ID can create a second order.
5. After cancel, reconcile `pending_cancel` until the broker confirms a terminal state. The executed portion remains in the ledger. After an unknown cancel outcome, inspect the refreshed state and broker history before requesting another cancellation.

## Interpret discrepancies

`GET /v1/accounts/{broker}` returns projected and broker-observed cash and positions plus observed minus projected differences. For fixture symbol LOST, the broker books execution before the submit reply fails. The account temporarily shows lower cash and more shares than the projection. After order reconciliation, the differences clear.

The paper ledger begins with the account snapshot captured on first startup. External orders, already-open orders, transfers, fees or simultaneous updates to positions and cash can cause residual differences. Reconcile known orders, re-read the account after activity settles, and compare the broker statement. Preserve the journal and investigate unresolved differences. The engine never adjusts balances to make a comparison pass. Average-price rounding at a broker can differ from the execution ledger.

## Errors and operating limits

- HTTP 422 identifies invalid input, an unavailable capability, fixture symbol or risk limit. Review the request and `GET /v1/brokers`.
- HTTP 409 identifies a reused ID with changed economic terms or an invalid action for the current state. Identical submissions return the existing order.
- HTTP 429 indicates the local broker-specific rolling-minute budget. Wait for calls to age out. Counts persist across restarts and apply to dispatch, status refresh and account operations. Startup account verification and the individual HTTP calls inside one adapter operation are outside this count.
- A broker's explicit rejection is a canonical `rejected` order. A non-success HTTP response, missing or malformed response, unknown native status, or inconsistent broker execution leaves a mutation uncertain. The paper adapter does not infer an order rejection from a transport error. A local status GET remains available while the broker is down.
- The API binds to loopback and assumes a trusted local operator. Preserve the entire data directory between restarts. Only one dispatcher can own a directory. Use separate directories for simulated and paper modes. Stop the process before backing up both databases. The event stream retains full history and has no compaction policy.

## Decision records

**ADR 1 — Local persistence.** One dispatcher plus SQLite avoids PostgreSQL and Redis setup for the offline slice. The dispatcher serializes broker commands. Local transactions commit intent and outbox together, then commit the claim before I/O. A crash between claim and send can leave an order uncertain even if the broker never received it. A restarted engine requires explicit reconciliation or drain and cannot fail over an ambiguous order.

**ADR 2 — Project cumulative observations.** Broker reports contain cumulative quantity and value. Within one transaction the projector validates identity and monotonicity, derives a fill delta, updates the order and appends stream events. Identical reports add no fills. The fill identifier is the client ID and cumulative quantity. The adapter can aggregate several underlying executions into one observed delta. The system does not support busts, corrections, corporate actions or replacements.

**ADR 3 — Transparent adapter boundaries.** A small synchronous Alpaca REST adapter exposes the exact paper origin, timeout, redirects and retry behavior. FastAPI serves blocking broker handlers through its worker threads. Reconciliation polls broker state on demand. The event stream reports locally observed changes. No broker WebSocket, market-data subscription or background polling is required. IBKR and Tradier only implement their fixture subsets.

**ADR 4 — Reproducibility.** Version 1 pins the contract, fixtures, routing matrix and dependency lock. The demo freezes the clock at the fixture timestamp. Runtime journal timestamps are UTC. There is no random seed for broker replay because every scenario is deterministic. Fixture prices are hand-authored, and CLI output and sample account totals can be checked without external access.
