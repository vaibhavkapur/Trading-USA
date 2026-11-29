# Pre-trade risk engine

A deterministic offline risk gate for simulated US equity limit orders. Prices and limits use integer USD cents, quantities use whole shares and event times use Unix milliseconds in UTC. Configuration is in `config/policy.json`. Run `cargo test --locked` to check the domain contracts.
