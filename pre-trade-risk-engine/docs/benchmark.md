# Decision latency baseline

Measured on 2026-11-29 with `cargo bench --locked --offline --bench decisions`. The release build used rustc 1.99.0 on an ARM64 MacBook Air with an Apple M5, 10 CPU cores, 16 GB RAM and macOS 26.5.1. The host was shared with other builds during the run.

The workload uses the checked-in policy and snapshot, the PAPER account and the ALFA mark of 10,000 cents. After 1,000 warm-up decisions, the driver timed 10,000 individual submissions using a monotonic clock. Half reserved eight shares and half hit the net cap. Every expected outcome was asserted. Each group of 16 decisions used a fresh in-memory SQLite store. Setup, order construction, execution confirmations and percentile calculation were outside the timed calls.

- Median decision latency was **17.292 µs**.
- The 95th percentile was **41.666 µs**.
- The 99th percentile was **72.792 µs**.

Percentiles use nearest rank. A separate Criterion run measured the sum of the two timed submissions in each allow/reject pair. Its central estimate was 46.932 µs per pair, with a reported interval of 44.252–49.685 µs across 20 samples. The per-decision percentiles above come directly from individual timings.

This baseline describes a single writer, a small ledger and memory-backed transactions. Durable disk commits, network hops, larger books and multi-writer contention require separate measurements.
