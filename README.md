# Institutional Order Management System

A local, event-sourced simulation for one USD account. Quantities are whole shares. Prices, fees and cash movements use integer US cents. Each command names an order, a client idempotency key and the expected order version (zero for submit). Each accepted transition increments that version.

Submit, cancel and quantity replacement request a mock gateway decision. An unknown decision remains outstanding until a correlated report resolves it. Executions may race an outstanding cancel or replacement. A complete fill closes the order. A confirmed cancellation releases the remainder. Rejection of a submit releases all shares.

Run the transition tests with `cargo test --locked`. A Rust toolchain and the locked crates are required for the build.

The SQLite journal, outbox and client receipt share a write transaction. Publication and acknowledgement are separate durable steps. A consumer transaction applies an event and records its ID together. Retry the original command after a lost response. A key reused with a changed payload returns a conflict.
