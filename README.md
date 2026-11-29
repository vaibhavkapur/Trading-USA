# Transaction Cost Analysis Engine

Compare the execution quality of two simulated equity schedules against the same market tape. The offline demo includes matched TWAP and VWAP buys and sells, a partial fill, a fee rebate, a stale quote and an unmatched control order.

## Run the demo

From this project directory, use Python 3.12. Installing the pinned dependencies requires a package index or local wheelhouse. All subsequent steps run offline.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.lock
python -m pip install --no-build-isolation --no-deps -e .
./scripts/demo.sh
```

Open `reports/demo/index.html` directly. The chart includes its JavaScript and the download links open sibling files. For a local read-only HTTP view, run `tca serve` and open <http://127.0.0.1:8000>. The same server exposes `/report.json`, `/orders.parquet` and the other report files.

To analyze your own normalized files, copy the fixture directory, update the inputs and manifest, and run the following command. Specify a new output directory for each changed dataset.

```sh
tca analyze --input /path/to/replay --config config/replay.json --output reports/replay-02
```

## Example results

The TWAP pair incurred **$14.95** of shortfall on $15,000 of arrival notional (**9.966667 bps**). The VWAP pair incurred **$15.30** on the same notional (**10.200000 bps**). The TWAP buy filled 80 of 100 shares. Its $6.40 executed slippage, $4.00 opportunity cost and $0.40 fees reconcile to $10.80. The sell order in each schedule cost $4.15.

Four of five parents have measurable shortfall. The unmatched control lacks an arrival benchmark. Six of eight fills have a fresh execution quote. Both late BETA fills still have valid five-second markouts. These are paired, hand-authored examples and establish no strategy ranking beyond this fixture.

## Architecture

```mermaid
flowchart LR
    I[Versioned manifest, CSVs and config] --> V[Polars parsing and domain validation]
    V --> M[Time-sorted quotes and trades per symbol]
    M --> C[Decimal order and fill costs]
    M --> D[Post-fill markouts]
    C --> A[Attribution and coverage]
    A --> R[Report bundle]
    D --> R
    R --> P[DuckDB Parquet and CSV exports]
    R --> H[Offline Plotly dashboard and read-only FastAPI]
```

## Measurement conventions

- Each parent specifies an arrival and an inclusive opportunity horizon. Both times must include an offset. The engine normalizes to UTC with microsecond precision. Fills inherit the parent symbol, side and currency.
- Prices are USD per share. Quantities are positive decimal shares. Fees are total USD per fill, including negative rebates. Input numbers support nine integer and six fractional digits. JSON serializes decimals as strings, with up to thirteen fractional places. Parquet stores typed decimals and timestamps.
- Buy sign is +1 and sell sign is −1. Positive execution costs are adverse. Let `A` be the arrival midpoint, `H` the horizon midpoint, `Q` requested shares, `q` filled shares, and `N` executed notional. Executed slippage is `sign × (N − qA)`. Opportunity cost is `sign × (Q − q) × (H − A)`. Fully filled orders have zero opportunity cost. Shortfall adds both costs and fees.
- One basis point is one ten-thousandth of the reference notional. Shortfall uses `QA`. Arrival slippage uses `qA`. VWAP deviation uses `q × market VWAP` and excludes fees. Market VWAP volume-weights trade prints for the symbol over the full closed order window. It becomes observable at the horizon.
- Effective spread is `2 × sign × (fill price − fill midpoint) / fill midpoint × 10,000`. Markout is `sign × (future midpoint − fill price) / fill price × 10,000`. Positive markouts favor the trader. Markouts use the latest fresh quote at or before the configured target, strictly after the fill.
- All midpoint lookups use quotes observed at or before the target. The maximum age defaults to three seconds inclusive. A stale quote retains its observation timestamp and produces an unavailable benchmark. Zero fills leave execution-rate metrics undefined.
- Aggregates sum dollar components and recompute bps on the combined arrival notional. Strategy, symbol and UTC arrival hour group parent orders. Venue attribution assigns executed shares and fees to their actual fill venues, and residual shares to an `(unfilled)` bucket. Each bucket reports eligible and covered records. A missing component propagates to dependent totals.

## Outputs and verification

`report.json` contains the schema version, input SHA-256 hashes, provenance, configuration, benchmarks with timestamps and quality codes, coverage, and all result tables. Orders, fills, markouts and attribution each have a CSV and Parquet export. Keep the bundle together. The JSON report supplies schema and context for its tabular downloads. The independent numeric oracle is in `fixtures/expected.json`.

```sh
ruff format --check src scripts tests
ruff check src scripts tests
pytest -q
python -m build --no-isolation
python scripts/benchmark.py
```

The benchmark measures parsing and hashing the fixture, validating inputs, calculating metrics, attribution and constructing the report in memory. It excludes process startup, dashboard rendering and export I/O. On macOS 26.5.1 arm64 with CPython 3.12.15, the median was **23.384 ms** over 50 iterations after one warm-up (5 parents, 8 fills, 11 quotes, 6 trades). This is a small-replay baseline. Full-session throughput has not been measured.

## Scope

The demo assumes a normalized synthetic consolidated quote stream, event-time ordering and an explicit parent horizon. TWAP and VWAP describe supplied fill schedules. The engine does not generate orders or simulate matching. Clock synchronization, exchange calendars, corrections, corporate actions, FX, latency and cross-impact require upstream modeling. Memory use scales with replay size. No credentials or external data entitlements are required.

The design decisions and operator recovery steps are in [the replay guide](docs/replay.md).
