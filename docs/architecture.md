# Architecture decisions

## 1. Embed the infrastructure for offline use

Axum handles versioned REST requests. Tokio sends synchronous SQLite work to blocking threads. Both the CLI and HTTP paths invoke the same command handler. A bundled SQLite engine keeps setup to one executable and one writable local database. WAL mode, FULL synchronous writes, foreign keys and immediate write transactions cover the commit boundaries exercised in the demo. The busy timeout is five seconds. Separate processes may race for the same order. The version comparison happens inside the write transaction.

The proposed PostgreSQL, SQLx and Kafka/Redpanda adapters are deferred. The local stream is a table of immutable journal references with monotonically increasing delivery offsets. Publication and acknowledgement use separate commits even on this single machine. This makes duplicate deliveries reproducible and keeps the journal, consumer and mock gateway contracts visible. A distributed port would need independent message payloads, partition ownership, durable broker-side routing keys and new operational tests.

## 2. Make delivery at least once

Each command transaction folds the order's history, validates its expected version, then inserts the journal event, outbox row and client receipt. An execution ID has a separate uniqueness constraint across the account. An exact execution retry with a fresh key gets the existing event even if the expected version has since advanced. An execution with different economics, or assigned to a different order, is rejected.

The relay selects the oldest pending outbox record, commits a stream delivery and then marks the record published. A crash in between produces another delivery. The consumer reads the first offset after its cursor. In one transaction it inserts the event ID into the inbox, updates projections and routes any request to the mock gateway. Only then does it acknowledge the offset. A crash before acknowledgement repeats the delivery. The inbox prevents applying the fill or routing a gateway request twice. Sequence gaps block the cursor and are visible in the worker log.

Kafka consumers can also see a record again after persisting an effect and crashing before committing the offset. Recording event identity and ledger effects together handles this boundary. The prototype uses one global order of delivery. A partitioned implementation would need a cutoff per partition for consistent reconstruction. [Apache Kafka delivery semantics](https://kafka.apache.org/43/design/design/#message-delivery-semantics)

## 3. Keep quantities and outcomes explicit

An order has a working status and an optional pending operation. A pending cancel or replacement retains the last confirmed quantity. A timeout marks that operation unknown. A correlated gateway report identifies the original request version separately from the latest expected order version. A complete fill clears the pending operation. A later mock response to that obsolete operation has no effect. If fills overtake a proposed reduction before gateway acceptance, the mock gateway rejects the reduction.

Market orders use whole shares (1 to 1,000,000 per order). A price in US cents is between 1 and 1,000,000,000, and a fee in US cents between 0 and 1,000,000,000. Signed 128-bit position ledgers accommodate every possible fill within the 64-bit journal sequence space. A buy debits price times quantity plus the fee. A sale credits proceeds less the fee. Cash starts at zero and represents cumulative cash movement. Reconciliation sums across all symbols.

The durable event envelope carries schema version 1, a database-local event ID, order ID, order version, UTC Unix milliseconds and a typed change. Order versions establish causality even when the system clock repeats or moves backwards. The database uses SQLite user version 1. Unknown database, event, snapshot, command and statement versions fail closed.

## 4. Replay without gateway side effects

The independent replay path folds the journal into a fresh in-memory book. A snapshot stores the live book and its applied event cutoff in one transaction. A rebuild atomically replaces the two projection tables and folds events through the durable inbox watermark. It can start at a snapshot or at the beginning. Rebuilding does not send orders or acknowledge stream deliveries. The worker can process any remaining backlog after the rebuild commits.

A broker statement declares its cutoff and includes order status, filled and open quantities, symbol positions, net cash and fees. Missing rows and zero-valued rows are distinct. A different cutoff must be resolved before comparing values. Reconciliation reads a single consistent book and never changes balances.
