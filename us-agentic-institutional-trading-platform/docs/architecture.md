# Architecture and engineering decisions

```mermaid
flowchart LR
  UI[Local terminal] --> API[FastAPI and role tokens]
  API --> Ticket[Durable research queue]
  Ticket --> Workers[Isolated sibling research workers]
  Workers --> Proposal[Hashed allocation proposal]
  Proposal --> Approval[Human approval]
  Approval --> Tx[SQLite OMS command transaction]
  Tx --> Risk[Rust risk decision]
  Risk --> Reservation[Reserved parent]
  Reservation --> EMS[C++ schedule]
  EMS --> SOR[Rust venue routing]
  SOR --> Intent[Durable child intent]
  Intent --> Guard[Final dispatch checks]
  Guard --> Venue[Independent simulated venue DB]
  Venue --> Fill[Scoped receipt and atomic ledger posting]
  Fill --> TCA[Positions, reconciliation and TCA]
  TCA --> UI
```

## ADR 1 • Process boundaries

FastAPI serves the control API, background research jobs and a static browser terminal. Each sibling retains its independently buildable source tree. Locked Python environments separate incompatible dependency versions. Native tools exchange bounded snapshots or protocol-specific fixtures via local subprocesses. The registry selects their arguments. Browser and agent inputs cannot select executables, command lines, filesystem paths or provider URLs. Research runs outside the order write transaction.

The core path uses the risk sibling's evaluator, the EMS sibling's scheduler and the router sibling's venue allocator. The OMS and TCA siblings independently reprocess the flagship demo's actual fills. FIX recovery and the multi-broker adapters run independent simulated counterparty sessions. The operations view consumes their verified results. Other analytics retain their native fixture identities, dates, asset universes and clocks.

## ADR 2 • Atomicity and ownership

The reference deployment uses SQLite and one write coordinator per simulated account. This preserves the transaction model used by the Rust risk and OMS siblings and keeps the demo runnable without a database daemon. PostgreSQL and distributed workers are future deployment choices. The account starts with 10,000,000 USD cents. Share quantities and ledger values are integers. Half-cent benchmark amounts use twice-cents fields, average-cost valuation uses rational arithmetic, and statistical estimates use floating point.

An immutable proposal contains its mode, account, policy version, full batch, limits and virtual expiry. A human-role credential approves its canonical SHA-256 hash. Consuming that approval, checking every parent against all outstanding reservations, writing the batch and storing the idempotent command receipt share one immediate write transaction. Rejection of any parent releases the entire batch. A linked replacement requires a confirmed canceled parent, a bounded remainder and a fresh approval. Concurrent replacement attempts serialize.

## ADR 3 • Dispatch and recovery

An order event and its pending child intent commit before venue access. The dispatcher reacquires the account lock, queries the venue by stable child ID and checks the reservation, data sequence, current policy, available depth, freshness, price, kill switch and cancellation. The local counterparty commits a scoped receipt to a separate SQLite database. Applying a fill, recording its identity, updating balances and marking the child complete commit together in the OMS.

A crash between databases can leave a venue receipt outstanding. Reconciliation blocks conflicting dispatches. Recovery reads the receipt, applies it exactly once to projections and preserves the original reservation until confirmed. A cancel request permits late receipts. Confirmed cancellation releases the remainder. A simulated counterparty can issue a revision to a confirmed fill's price or fee. Both report versions remain in the audit trail, and a restart replays pending corrections. The average-cost and TCA projections use the revised fill.

## ADR 4 • Research, clock and market data

The pairs sibling registers its configuration, trains on chronological formation windows, selects on validation results and evaluates a final holdout. The run manifest contains code and dataset hashes, split boundaries, fees, seed, parameters and output hash. The holdings, cash and executable quote inputs are captured with the ticket. A dedicated sizing worker uses the portfolio sibling's lot rounding and constraints. Filing claims include source references and acceptance times. Earnings and filing examples are labeled by issuer.

The clock advances on explicit operator commands and scheduled release slots. A paused simulation retains its current virtual time. The US equities calendar contains a finite set of synthetic sessions with an explicit holiday closure, early close and daylight-saving transition. Unknown sessions fail closed. TWAP, VWAP and POV use three bounded slots with a declared historical volume shape or synthetic observed volume. A working child consumes displayed liquidity. The historical research fill model, ITCH replay, and the equity counterparty model remain distinct.

The ITCH sibling parses the committed binary fixture and checks its final book against a golden checkpoint. The derived top-of-book stream has an explicit transport sequence. Demo C skips one delivery, invalidates the affected book and verifies that ordinary updates cannot restore validity. An operator checkpoint reopens it. The displayed book represents a single venue.

## ADR 5 • Mode and data isolation

The interactive desk, scripted demonstration and subsystem replays use separate databases or temporary directories. Only fixture executables are reachable from the flagship. Compose isolates runtime networking. The named paper profile reports eligibility status without constructing an external broker client. The multi-broker sibling retains its separately configured paper adapter. Registry validation exercises its offline fixtures.

Every journal record references the previous hash and increments its aggregate version. Replay independently verifies event sequencing and reconstructs the materialized objects. The read-only overview and operations pages use those objects. The externally visible contract is the v1 JSON Schema and the documented error codes.
