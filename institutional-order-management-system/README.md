# Institutional Order Management System

An event-sourced Rust service for one simulated USD equities account. Its offline demo submits 100 shares, books a partial fill, cancels the remaining 60 and restarts two workers at different commit boundaries. It checks the recovered book against full replay, a snapshot rebuild and a hand-authored broker statement.

## Run the demo

Install Rust via rustup, a C build toolchain for bundled SQLite, and Python 3 for the demo driver. Run these commands in this directory. The first build downloads the pinned toolchain and crates. After that the demo runs offline.

```sh
cargo fetch --locked
CARGO_NET_OFFLINE=true ./scripts/demo.sh
```

The demo creates a temporary database and launches each worker in a separate process. Two injected crash messages on stderr are expected. The final output includes these values.

```json
{
  "order_id": "DEMO-1", "status": "canceled", "version": 5,
  "filled_shares": 40, "canceled_shares": 60, "position_shares": 40,
  "cash_cents": -501040, "fees_cents": 40,
  "stream_records": 6, "applied_events": 5, "reconciliation_breaks": []
}
```

## Architecture

```mermaid
flowchart LR
    A[Axum REST or local CLI] --> B[Validate command and order version]
    B --> C[SQLite transaction]
    C --> J[Order journal]
    C --> K[Client receipt]
    C --> O[Outbox]
    O --> S[Durable event stream]
    S --> I[Consumer inbox]
    I --> P[Order and position projections]
    I --> G[Mock execution gateway]
    G -->|Correlated decision| J
    G -->|Decision outbox row| O
    F[Mock broker fills] --> A
    J --> R[Replay and rebuild]
    R --> P
    P --> X[Reconcile at statement cutoff]
```

Journal, receipt and initial outbox append share one transaction. Each gateway decision also commits with its outbox row. The publisher can deliver an event twice. Consumer effects and the event inbox commit together before offset acknowledgement. The order projection can lag a command receipt. [Architecture decisions and delivery semantics](docs/architecture.md)

## Use the HTTP service

Generate three distinct local tokens. The default port is 8080 and can be overridden with `OMS_PORT`. The server starts its worker automatically and recovers the same database on restart. The demo above needs no tokens.

```sh
export OMS_READER_TOKEN="$(openssl rand -hex 32)"
export OMS_TRADER_TOKEN="$(openssl rand -hex 32)"
export OMS_BROKER_TOKEN="$(openssl rand -hex 32)"
cargo run --locked -- local.sqlite serve
```

From a shell with the same exported tokens, submit the first fixture command and read the projected order. Commands accept JSON schema version 1. Retries must preserve the original client key and payload.

```sh
python3 -c 'import json; print(json.dumps(json.load(open("fixtures/commands.json"))[0]))' |
  curl -sS -H "Authorization: Bearer $OMS_TRADER_TOKEN" -H 'Content-Type: application/json' \
    --data-binary @- http://127.0.0.1:8080/v1/commands
curl -sS -H "Authorization: Bearer $OMS_READER_TOKEN" http://127.0.0.1:8080/v1/orders/DEMO-1
```

- `POST /v1/commands` accepts submit, cancel and quantity replacement from the trader role. The broker role can submit fills and correlated gateway reports. A command receipt contains its event ID and order version.
- `GET /v1/orders/{id}` reads an order. `GET /v1/state` returns the order and position book with its applied event cutoff. All three roles have read access.
- `GET /v1/metrics` reports journal size, pending publication, consumer lag and outstanding unknown outcomes.
- `POST /v1/reconcile` accepts a mock statement and returns field-level breaks at the same cutoff. A matching statement produces an empty array.

A submit starts at expected version 0. Tags for command kinds are `submit`, `replace`, `cancel`, `fill` and `resolve`. For submit/cancel/replace, the optional `outcome` scripts the mock gateway and defaults to `accept`. Set it to `unknown` to exercise uncertain execution, or `reject` to exercise rejection. A replacement specifies the new total shares. The fixture contains complete submit, fill and cancel envelopes. [Command examples](fixtures/commands.json) · [Resolving an unknown outcome](docs/operations.md)

## Operate the journal locally

The CLI accepts a database path followed by an operation. Run `cargo build --locked` once, then use the executable directly. This example reconstructs the fixture in a fresh local database.

```sh
oms=target/debug/institutional-oms
for index in 0 1 2; do
  python3 -c 'import json,sys; print(json.dumps(json.load(open("fixtures/commands.json"))[int(sys.argv[1])]))' "$index" |
    "$oms" example.sqlite command
  "$oms" example.sqlite worker
done
"$oms" example.sqlite snapshot
"$oms" example.sqlite replay
"$oms" example.sqlite rebuild --full
"$oms" example.sqlite reconcile < fixtures/statement.json
```

`worker` drains pending events and exits. `state` reads the live projections. `snapshot` saves a consistent projection and watermark. `rebuild` uses the latest available snapshot and its journal suffix. `rebuild --full` starts from event one. Reconciliation exits with status 2 when it finds a difference. [Failure modes and recovery](docs/operations.md)

## Verify and measure

```sh
cargo fmt --check
cargo clippy --locked --all-targets -- -D warnings
cargo build --locked --all-targets
cargo test --locked --all-targets
./scripts/benchmark.sh 250
```

The benchmark times one serial writer using the same transaction and worker code as the service. Each synthetic order produces three client commands and five journal events. The timer includes durable writes, routing, projection and draining after each command. It excludes compilation, startup, HTTP transport and the final replay comparison. Each run uses a fresh on-disk WAL database with FULL synchronous mode.

Measured on November 29, 2026 on a 10-core Apple M5 MacBook Air, macOS 26.5.1, Rust 1.99.0, release profile. After one warm-up, three consecutive runs of 250 orders each took 0.603, 0.519 and 0.507 seconds. Median throughput was **1,446 client commands/s** and **2,410 projected events/s**. Each run verified 1,250 applied events, zero pending deliveries and equality with journal replay. Host load and filesystem caching can affect these short runs.

## Scope and assumptions

The fixture uses whole shares, integer USD cents and zero starting cash. Cash is the net movement from executions and fees. The prototype models market orders, aggregate positions and explicit mock execution reports. It permits short positions. Opening balances, buying-power checks, tax lots, multi-account allocation, exchange calendars, late trade corrections and corporate actions are outside this slice.

The local stream and SQLite storage keep the demo independent of servers and credentials. Throughput is bounded by one writer, synchronous commits and replaying an order's history on command intake. PostgreSQL, Kafka/Redpanda, live broker connectivity, high availability and regulatory controls are outside this implementation. Journal and delivery records are retained for the life of the database. All committed market examples are synthetic. [Fixture provenance and units](fixtures/README.md)
