# Smart order routing engine

Replay one US equity limit order across three synthetic venues. The simulator makes each routing decision from the current book, reserves shares until the venue answers, and records the price and fee of each fill. The same input tape runs against three policies.

## Run the comparison

Use Rust 1.99.0 with Cargo and Python 3.9 or later. The project uses only their standard libraries. With the toolchain installed, the build and demo work offline.

```sh
python3 scripts/demo.py
```

For the full audit trail of an individual replay or a new seeded scenario, run:

```sh
cargo run --locked --offline -- config/venues.sor fixtures/outage.sor cost
python3 scripts/generate.py --case stress --seed 17 > /tmp/sor-17.sor
python3 scripts/demo.py /tmp/sor-17.sor
```

The CLI accepts `price`, `cost` and `single:VENUE`. It writes versioned JSON Lines to stdout. A `decision` explains why a venue was selected or skipped. A `submit` reserves shares. A `balance` gives the filled, reserved and free quantity after each event batch. The final `metrics` row reconciles the parent.

## Measured comparison

Both fixtures use seed 42 and a 1,000-share buy with a $100.01 limit. Each policy starts with its own copy of the same quotes, fees and latency settings. Effective cost is measured in cents per **filled** share relative to the simulated arrival midpoint, including fees and rebates. Read it alongside fill rate because the single-venue policy leaves 450 shares open at expiry.

```text
Scenario   Policy        Filled   Fill rate   Effective cost (¢/filled share)
demo       price          1000      100%          0.680
demo       cost           1000      100%          0.560
demo       single:ALPHA    550       55%          0.800
outage     price          1000      100%          0.650
outage     cost           1000      100%          0.650
outage     single:ALPHA    550       55%          0.800
```

All three initial offers are $100.00. In the ordinary replay, the cost-aware policy moves 300 shares from ALPHA, which charges $0.003 per share, to CHARLIE, which rebates $0.001. That saves $1.20 on the parent. In the outage replay, CHARLIE goes down with a child in flight and BRAVO's offer shrinks to 200 shares. Both multi-venue policies finish with 550 at ALPHA, 200 at BRAVO and 250 at CHARLIE after its recovery. The reference results were measured on an arm64 Mac with Rust 1.99.0 and Python 3.9.6. They measure simulated execution quality.

## Architecture

```mermaid
flowchart LR
    T[Scenario and venue policies] --> Q[Timestamped event queue]
    Q --> B[Venue status and top of book]
    B --> G[Freshness, price limit and protected quote checks]
    G --> A[Deterministic allocator]
    A --> R[Reserve and submit child]
    R --> Q
    Q --> E[Venue arrival or cancel acknowledgment]
    B --> E
    E --> L[Fill ledger and available shares]
    L --> A
    L --> M[Audit trail and cost report]
```

- Price-first minimizes the side-adjusted raw price. Cost-aware adds the signed fee per share to that score. Single-venue restricts candidates to the named venue. Lower scores win, then venue identifier breaks ties.
- Each venue can have one child outstanding. A child is capped at displayed size, the venue clip and free parent shares. It carries the quoted price as its limit. Both dispatch and execution apply the fresh protected-price constraint.
- Competing venue arrivals consume shares from the current snapshot. The IOC remainder expires immediately. A cancel request leaves the child reserved until it executes or cancellation is acknowledged. The parent deadline stops new submissions and begins draining outstanding children.

The model covers a single symbol, one displayed price level per side, fixed travel times, immediate execution reports, signed taker fees and whole-share quantities. It omits depth queues, hidden liquidity, market impact, market sessions, broker connectivity and execution opportunity cost for unfilled shares. Its protected-price check is a simplified simulation rule. Regulatory certification is outside the scope of the simulator. All inputs are locally generated synthetic data.

## Verification and replay contracts

```sh
cargo fmt --check
cargo clippy --locked --offline --all-targets -- -D warnings
cargo test --locked --offline
python3 -m unittest discover -s tests -v
```

The integration suite regenerates the two demo fixtures, compares six complete trace digests and summaries, then checks independent ledgers for 96 generated buy/sell policy replays. It checks every submit and fill against visible prices and size and reconciles every child's terminal outcome. CI repeats these checks and builds and runs the release demo.

File grammar, time ordering, midpoint arithmetic and failure recovery are documented in the [replay contract and operator guide](docs/replay.md).
