# Pre-trade risk engine

A deterministic offline risk gate for simulated US equity limit orders. Prices and limits use integer USD cents, quantities use whole shares and event times use Unix milliseconds in UTC. Configuration is in `config/policy.json`. Run `cargo test --locked` to check the domain contracts.

The gate checks quantity, limit notional, a symmetric basis-point collar, restricted symbols, freshness, order rate and worst-case marked exposure per account. It considers every open buy and sell independently. A pending hedge cannot fund another order before it fills.
