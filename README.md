# Pre-trade risk engine

A deterministic offline risk gate for simulated US equity limit orders. Prices and limits use integer USD cents, quantities use whole shares and event times use Unix milliseconds in UTC. Configuration is in `config/policy.json`. Run `cargo test --locked` to check the domain contracts.

The gate checks quantity, limit notional, a symmetric basis-point collar, restricted symbols, freshness, order rate and worst-case marked exposure per account. It considers every open buy and sell independently. A pending hedge cannot fund another order before it fills.

SQLite commits each decision, reservation and audit entry in a single immediate transaction. A confirmed partial fill moves shares to the position and keeps the remainder reserved. Cancel and broker reject release the remainder. Duplicate confirmations are idempotent. Conflicting events latch the gate closed.

A host-provisioned operator capability gates account/global switches and policy replacement. Scope, revisions and rejected control requests appear in the audit. Only the next valid policy revision can take effect. Tightening a limit preserves open commitments and applies the new limit to subsequent proposals.
