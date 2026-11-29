# Crypto Market Making Simulator

Replay a synthetic BTC/USD session through a local two-sided market maker. Compare fixed-spread and inventory-skewed quotes on identical market events. The simulator records queue position, fills during cancellation, inventory, fees, FIFO PnL and forward markouts. All performance figures are simulated.

## Run the demo

From this directory, with Python 3.9+ and the Rust 1.99.0 toolchain installed:

```sh
./scripts/demo.sh
```

This builds the dependency-free Rust core offline and runs both policies and both queue models on the two committed tapes. Each run starts flat with zero cash. No Python packages, network connection, credentials or exchange account are needed. If installing Rust for the first time, install the pinned toolchain with `rustup toolchain install 1.99.0 --profile minimal` before going offline.

To inspect one replay, write its outputs to a new directory:

```sh
./scripts/demo.sh fixtures/volatile_thin.jsonl --policy skew --queue conservative --out runs/volatile
cat runs/volatile/session-1/skew-conservative/fills.jsonl
```

`events.jsonl` records book marks, quotes, queue depletion, cancel requests, acknowledgments, fills and feed resets. `fills.jsonl` adds each fill's USD fee and horizon markout. `summary.json` records policy settings, source, grid, UTC times, tape SHA-256 and reconciled attribution. Specify `--json` for machine-readable stdout and `--config PATH` for a different configuration.

## What the demo measures

The two authored tapes start at 2025-01-01 00:00:00 UTC. Each has 37 market frames over 2.4 seconds. The calm tape starts with six lots at the touch and a four-tick spread. The volatile tape has one lot at the touch, a six-tick spread and a midpoint range of $66. One simulated tick is $1 and one lot is 0.001 BTC. The price and size paths are specified directly, so the recorded seed is null. Rebuild both files with `python3 scripts/fixtures.py`.

On the volatile tape, with conservative queueing and a 0.5 bp simulated maker fee:

```text
Policy   Fills   Peak lots   End lots   Realized USD   Unrealized USD   Fees USD     Net USD       200 ms markout USD
fixed        8           6          6         -0.249            0.003   0.07198980   -0.31798980                -0.201
skew         5           6          3         -0.075           -0.027   0.04499445   -0.14699445                -0.294
```

The skewed policy initially bids $59,998 for three lots and offers $60,002 for three. The bid fills 20 ms into the tape. At 200 ms the policy lowers its bid to $59,993. It requests cancellation at 400 ms, then fills at 420 ms, before the 440 ms deadline. Inventory reaches +6 lots. The midpoint at the second fill's 200 ms horizon implies a −$0.093 markout for that fill. On the calm tape the conservative fixed policy earns $0.024 gross and pays $0.0539994 in fees, ending at −$0.0299994 net. The exact eight-run report is in [the regression fixture](fixtures/expected.json).

## Architecture and assumptions

```text
Authored JSONL or optional public WebSocket capture
    → Python venue decoder and validated BTC/USD book
    → v1 integer tick/lot event stream
    → Rust quote policy, order lifecycle and queue simulation
    → versioned JSONL journal
    → Python decimal FIFO ledger and midpoint markouts
    → comparison report and optional Parquet fills
```

- The fixed policy places quotes two ticks either side of the midpoint. The skewed policy shifts the center down for long inventory and up for short inventory, by up to four ticks. The bid rounds down and the ask rounds up. Each side reserves capacity for its entire outstanding size, including pending cancellations.
- A new quote joins behind displayed volume at its price. Only eligible maker-side prints at or through that price can consume the queue. The optimistic sensitivity case starts at the front. Size decreases in the public book give no queue credit. The core suppresses quotes beyond observed depth and prevents quotes from crossing the public book at entry or each other.
- A quote becomes active on a book observation. Its replacement must wait for acknowledgment of a previous same-side cancellation and a book observation. Cancel latency is 40 ms. An acknowledgment due exactly at a print takes effect first. Entry latency is zero. The market path is fixed, and orders have no impact on public prices or prints.
- PnL uses FIFO realized gains, midpoint unrealized gains and exact decimal maker fees. Each run checks net PnL against cash after fees plus marked inventory. The fee parameter is illustrative. Reported markout is signed fill quantity times the change from execution price to the midpoint as of the horizon, summed in USD over covered fills. It is a separate diagnostic and does not enter PnL twice.
- Replays use receive order and UTC receive time. Exchange batching, hidden liquidity, uncertain priority, clock differences and transport latency limit the interpretation of fills. Feed resets discard simulated working orders and retain inventory. A run ending in a gap explicitly flags its last-known valuation. Final inventory is marked without a liquidation trade. These two small synthetic paths support regression and comparison, not an estimate of live returns.

## Optional capture and Parquet

Use Python 3.12 for the pinned optional packages. Public capture opens only the built-in public endpoints, subscribes to BTC/USD feeds and writes a local tape. Choose a fresh destination. Confirm current product increments, permitted usage in your jurisdiction, and applicable access terms or fees before connecting. The repository includes only authored synthetic data. See [Coinbase market-data terms](https://www.coinbase.com/legal/market_data) and [Kraken terms](https://www.kraken.com/legal).

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-capture.txt -r requirements-parquet.txt
mkdir -p runs
PYTHONPATH=src python -m mm.capture kraken runs/kraken.jsonl --seconds 30
./scripts/demo.sh runs/kraken.jsonl --out runs/kraken-replay --parquet
```

Use `coinbase` for the Coinbase adapter. To export synthetic fills, run `./scripts/demo.sh --out runs/parquet --parquet` with the Parquet dependencies installed. Parquet preserves integer ticks and lots, exact USD amounts as decimal strings and session/config metadata in its schema. Capture grids are finer than the demo grid. Configure quote widths, sizes and inventory in the captured instrument's units before interpreting a comparison.

## Verification and benchmark

```sh
cargo fmt --check
cargo clippy --offline --locked --all-targets -- -D warnings
cargo test --offline --locked
cargo build --offline --locked
PYTHONPATH=src python3 -m unittest discover -s tests -v
./scripts/demo.sh --out runs/check
diff -u fixtures/expected.json runs/check/summary.json
PYTHONPATH=src python3 scripts/benchmark.py
```

CI also checks Python formatting and linting with Ruff 0.17.6 and verifies a Parquet round trip. The public connection smoke test is opt-in via `MM_PUBLIC_SMOKE=1`. Recovery and reconnect tests run offline with synthetic messages and a scripted socket.

One measured benchmark on arm64 macOS 26.5.1, ten logical CPUs, Python 3.9.6 and release-mode Rust 1.99.0 took **406 ms median** over 25 warm repetitions (159 ms minimum). Each repetition loaded the same 74 frames, launched eight replay processes and computed all reports in memory. Compilation, file export and sockets were excluded. Process startup and host load affect this measurement. It describes the small end-to-end demo, not per-event exchange latency.

See the [protocol, design decisions and recovery guide](docs/replay.md).
