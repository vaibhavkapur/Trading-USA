# Pre-trade risk engine

A Rust risk gate for simulated US equity limit orders. An approval reserves exposure before the caller receives the decision. The offline demonstration uses two fictional accounts and shows which orders exceeded policy, which execution events released capacity, and when the operator stopped trading.

## Run the demo

From this directory, use Rustup and a C compiler for bundled SQLite. Rustup selects the version in `rust-toolchain.toml`. On a new machine, fetch the locked dependencies once. The replay, dashboard and tests then run offline.

```sh
cargo fetch --locked
CARGO_NET_OFFLINE=true ./scripts/demo.sh
```

The script compares a 33-event replay against the checked-in expected output, runs a concurrent burst, and prints a command to open the replay database in the dashboard. Each run creates a fresh temporary directory. An excerpt follows.

```text
order start v1 ALLOW
order overflow v1 REJECT NET_EXPOSURE
execution partial applied
execution partial duplicate
execution cancel applied
order replacement v1 ALLOW
```

```text
burst workers=16 allowed=8 rejected=8 reserved_shares=8
post-switch HEDGE REJECT GLOBAL_KILL
```

To explore the replay separately, choose an unused database filename.

```sh
cargo run --locked -- replay fixtures/session.json session.sqlite
cargo run --locked -- serve session.sqlite 8080
```

Open the decision review at [localhost:8080](http://127.0.0.1:8080/). Expand a decision to see its order, reasons, projected exposures and effective limits. The same server exposes the ordered JSON audit at `/api/v1/audit` and Prometheus counters at `/metrics`. It binds to loopback and opens SQLite read-only. Omit the database argument to replay entirely in memory.

## Decision and settlement

```mermaid
flowchart LR
    O[Order intent] --> T
    P[Policy and marked positions] --> T
    T[SQLite immediate transaction] --> G{Risk checks}
    G -->|Pass| R[Reserve remaining shares]
    G -->|Fail| J[Record rejection]
    R --> A[Commit ledger and audit]
    J --> A
    A --> D[Return decision]
    E[Confirmed fill, cancel or reject] --> T2[Update position and remaining shares atomically]
    T2 --> A
    A --> V[Decision dashboard]
```

- **Order checks.** Quantity and limit notional have inclusive maxima. The symmetric collar compares the limit price with the mark in basis points. Accounts must exist, identifiers must be valid, and restricted symbols are denied. Quotes for the proposed order, nonzero positions and open reservations must be present and fresh. A future timestamp also fails the check.
- **Exposure.** For each symbol, begin with signed settled shares times the mark. Extend the upper endpoint by all open buys and the lower endpoint by all open sells, including the candidate. Reserve each share at the greater of mark and limit. Gross is the sum of each symbol's largest absolute endpoint. Absolute net is the larger magnitude of the two portfolio endpoints. A pending hedge or cancel cannot free capacity. The default gross cap is $1,000 and absolute net cap is $800 per account.
- **Rate.** Every submitted order for the account counts, including rejected and repeated IDs. At time `t` the gate includes prior attempts in `(t − window, t]`. The default allowance is 16 attempts per second. Orders at the same timestamp serialize.
- **Settlement.** Fills carry incremental whole shares and a unique execution-event ID. The transaction updates the signed position and reduces the reservation by precisely the confirmed quantity. A terminal cancel or reject releases the outstanding remainder. An identical execution retry has no second effect. Reusing an order ID yields a rejection even after the order closes.
- **Controls.** Local operator authorization gates account/global kill switches and sequential policy revisions. Kills stop new approvals while confirmed executions continue to settle. An invalid replacement keeps the last approved policy. A conflicting event, overfill or unknown execution latches the session closed.
- **Contracts.** The scenario envelope, database ledger, audit records and decisions use schema version 1. The policy revision is a separate value. Prices and limits use integer USD cents, positions use signed whole shares, and input times use Unix milliseconds UTC. Wide projections serialize as decimal integer strings. Audit sequence is the commit order. The initialization record uses timestamp zero and carries the starting policy and timestamped snapshot.

## Verification and measurement

```sh
cargo fmt --all -- --check
cargo clippy --locked --offline --all-targets -- -D warnings
cargo build --locked --offline --release
cargo test --locked --offline
./scripts/bench.sh
```

The replay oracle specifies 7 approvals and 13 prohibited orders. The integration test compares every decision, reason list and control/execution outcome. All 13 prohibited orders were rejected. Property tests compare gross and net projections with exhaustive fill combinations on two symbols. Concurrency tests check generated order bursts and 16 independent database connections. Failure tests inject unavailable storage, a failed commit path, malformed state, stale data, invalid policies and inconsistent executions.

The release benchmark measured **72.792 µs p99** across 10,000 single-threaded decisions with in-memory SQLite on an Apple M5. It alternates an eight-share approval with a one-share exposure rejection, confirms a cancel outside the timed section, and resets the fixture every eight pairs. Each timed call includes locking, policy evaluation, reservation handling, audit serialization and transaction commit. It excludes file I/O, transport and dashboard rendering. See the measured percentiles and runtime details in [the benchmark record](docs/benchmark.md).

## Scope

The fixture starts at 2025-12-01 14:30:00 UTC. Its account names, symbols, marks and events were authored for this project. The scenario records provenance and seed zero. Explicit events determine replay order. Thread scheduling can change which worker wins the burst.

This is an offline, single-host prototype. SQLite serializes writers and the ledger is rewritten per transaction. The snapshot has a bounded lifetime and there is no quote feed, cash ledger, execution-price accounting, margin model, intraday calendar, short-locate check or broker adapter. The fixture's operator and guest are simulated identities. Local files and the embedding process are trusted. This software is not a certified regulatory control.

[Architecture decisions](docs/decisions.md) · [Operator recovery guide](docs/operations.md) · [Full expected replay output](fixtures/expected.txt)
