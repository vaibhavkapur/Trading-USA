# ETF Arbitrage Simulator

Replay seven artificial dislocations in SYN, a two-stock ETF. Each trial compares the market price with a synchronized basket estimate, tries to trade one unit, and accounts for every filled share. The default session shows how a $6.00 midpoint premium becomes a **$3.25 expected loss** after costs, and how an incomplete hedge can lose money even when its entry signal is positive.

## Run the offline demo

From this project directory, with Python 3.9 or later:

```sh
./scripts/demo.sh
```

The command prints the absolute run directory. Open its `dashboard.html` to inspect the quotes, fills, cost attribution and sensitivity results. The adjacent `report.json` contains the full-precision audit record, input hashes, configuration and provenance. Identical inputs and software produce identical output. The demo uses only the Python standard library and local files.

```sh
./scripts/demo.sh --feed fixtures/session.json --config config/base.json --output output
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 scripts/benchmark.py
```

Run all cells in [the replay notebook](notebooks/replay.ipynb) using a Python 3 Jupyter kernel. The tests also execute every code cell headlessly. To rebuild the input feed, run `python3 scripts/make_fixture.py`. The scenarios are authored explicitly and the fixture records a null random seed.

To build and install the wheel in a virtual environment, run the following commands. Packaging uses the build dependencies pinned in [pyproject.toml](pyproject.toml). The installed command includes the fixture and default settings.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip wheel --no-deps --wheel-dir dist .
python -m pip install --no-deps dist/*.whl
etf-replay --output output
```

## Measured outcomes

The synthetic session executed three of seven opportunities. Two complete conversions settled for **+$49.51** combined. The open partial hedge marked at **−$18.74**, giving **+$30.77** across the independent trial ledgers.

- **Thin premium.** The $6.00 midpoint gap falls to $1.00 after crossing both spreads. Commissions, modeled slippage, carry and the conversion fee reduce expected P&L to −$3.25. The engine submits zero legs.
- **Premium creation and discount redemption.** The two directions settle for +$23.75 and +$25.76. A 2-for-1 ALP split doubles the creation trade’s ALP shares before settlement.
- **Partial hedge.** Only 15 of the 50 requested BET shares fill. BET then rises $1.50, producing −$52.50 in tracking P&L relative to the complete stock hedge. That effect is already included in the closing mark.
- **Other rejections.** One opportunity disappears during the 200 ms latency window. One decision book contains a stale constituent and another exceeds the cross-symbol timestamp limit.

The sensitivity runs change one assumption across the same fixture. Immediate arrival executes four trades for +$118.01 total. At 500 ms, all actionable gaps have closed. Tenfold commissions produce −$1.40 across three executions. Fourfold slippage gives +$22.22. Removing short borrow prevents every entry. [Expected results](fixtures/expected.json)

The base replay took a median **1.13 ms per seven-episode session** over 200 timed iterations on an Apple M5 MacBook Air with 16 GB RAM, macOS 26.5.1 arm64 and CPython 3.9.6. The runner loads the fixture once, warms up once and times decisions, fills and settlement with `perf_counter_ns`. File I/O, rendering and sensitivity trials are outside the timed region.

## Architecture

```mermaid
flowchart LR
    A[UTC quote snapshots and split events] --> B[Effective basket and quote checks]
    B --> C[Bid and ask basket estimates]
    C --> D[Cost and borrow checks]
    D --> E[Latency and depth-limited fills]
    E --> F[Split-adjusted positions and conversion]
    F --> G[Cash ledger and P&L attribution]
    G --> H[JSON audit and offline dashboard]
```

[Feed and schema](src/etf_arb/feed.py) · [Valuation](src/etf_arb/model.py) · [Execution](src/etf_arb/execution.py) · [Ledger](src/etf_arb/ledger.py) · [Model decisions and recovery guide](docs/model-and-operations.md)

## Assumptions and limitations

Each episode starts flat with its own zero-cash incremental ledger. The basket delivers **100 ETF shares** against **100 ALP, 50 BET and $100 cash** before the split. Basket prices are synthetic intraday estimates. Official fund NAV, trading calendars, real borrow locates, live order routing and authorized-participant access are outside this model.

Each leg receives one immediate-or-cancel attempt against displayed depth. The model uses deterministic price paths and a shared arrival time for all legs. Complete units undergo a hypothetical conversion at the closing timestamp. Partial positions remain open at closing midpoints, with future unwind costs and overnight exposure outside the reported P&L. The reported aggregate adds independent trials and does not represent a compounded portfolio return.
