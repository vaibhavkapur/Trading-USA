# Smart order routing engine

Offline US equity execution simulator. Build and check the three synthetic venue contracts with `cargo test --locked --offline`. Run `cargo run --offline -- config/venues.sor fixtures/demo.sor cost` to replay a scenario and print versioned JSON Lines. Rust 1.99.0 is pinned. Prices and signed fees use USD 0.0001 per share, sizes use whole shares, and times are milliseconds relative to a UTC Unix epoch in the fixture. Top-of-book snapshots replace displayed liquidity.

Price-first ranks executable quotes by raw price. Cost-aware ranks side-adjusted price plus the signed taker fee. Both break ties by venue identifier and cap each allocation at remaining unreserved quantity, executable displayed size and the venue clip. A single-venue reference policy uses the same constraints.

The event queue rechecks marketable IOC children at venue arrival. A timeout or parent deadline starts a delayed cancel. Reconciliation releases reserved shares exactly once, on fill plus IOC expiry, rejection, or cancel acknowledgment. Routing stops at the deadline and drains outstanding children.

Quotes are fresh through the configured maximum age, inclusive. At dispatch and execution, a fresh, online protected quote with displayed size blocks a worse raw price, even on the single-venue baseline. A venue transition invalidates its snapshot. Recovery requires a new quote. These are simulation constraints inspired by trade-through protection. Regulatory certification is outside the project scope.
