# Smart order routing engine

Offline US equity execution simulator. Build and check the three synthetic venue contracts with `cargo test --locked --offline`. Run `cargo run --offline -- config/venues.sor fixtures/demo.sor` to validate a scenario. Rust 1.99.0 is pinned. Prices and signed fees use USD 0.0001 per share, sizes use whole shares, and times are milliseconds relative to a UTC Unix epoch in the fixture. Top-of-book snapshots replace displayed liquidity.

Price-first ranks executable quotes by raw price. Cost-aware ranks side-adjusted price plus the signed taker fee. Both break ties by venue identifier and cap each allocation at remaining unreserved quantity, executable displayed size and the venue clip. A single-venue reference policy uses the same constraints.
