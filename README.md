# Institutional Order Management System

A local, event-sourced simulation for one USD account. Quantities are whole shares. Prices, fees and cash movements use integer US cents. Each command names an order, a client idempotency key and the expected order version (zero for submit). Each accepted transition increments that version.

Submit, cancel and quantity replacement request a mock gateway decision. An unknown decision remains outstanding until a correlated report resolves it. Executions may race an outstanding cancel or replacement. A complete fill closes the order. A confirmed cancellation releases the remainder. Rejection of a submit releases all shares.

Run the transition tests with `cargo test --locked`. A Rust toolchain and the locked crates are required for the build.

The SQLite journal, outbox and client receipt share a write transaction. Publication and acknowledgement are separate durable steps. A consumer transaction applies an event and records its ID together. Retry the original command after a lost response. A key reused with a changed payload returns a conflict.

Run `cargo run --locked -- sample.sqlite command < request.json` and then `cargo run --locked -- sample.sqlite worker` to route and project pending events. A request can script the gateway outcome as `accept`, `reject`, or `unknown`. The mock broker supplies fills explicitly with an execution ID, shares, price and fee. Reusing an execution ID with changed economics is a conflict.

Use `state` to read the projected book, `replay` for the authoritative journal fold and `snapshot` to save the current projection. `rebuild` restores the latest snapshot then applies its journal suffix through the consumer watermark. `rebuild --full` starts from event one. Rebuilds are atomic. Reconcile a book with `reconcile < fixtures/statement.json`. A statement must use the same event cutoff. Breaks report both values and exit with status 2.
