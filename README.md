# Market Microstructure Analytics

Replay event-level equity data, compare venue-local and observed composite liquidity, and measure trade outcomes with explicit coverage. The offline demo uses 198 deterministic synthetic events for ALFA and BRVO on XNAS and XNYS across two regular-session excerpts.

## Run the demo

From this project directory, use Python 3.12 with the IANA timezone database installed.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
./scripts/demo.sh
```

Open `dashboard.html` inside the output directory printed by the command. Select a symbol and book scope to compare the sessions side by side. The HTML, charts and analytics run locally. Only the initial package installation requires a package index or a prepopulated wheelhouse. For an explicit output location, use `microstructure replay --dataset fixtures --config config/replay.json --out runs/my-replay`.

## Example results

The demo emits **396 feature rows**, **280 trade/scope/horizon outcomes** and **30 quality records**. For simulated ALFA, the observed composite median spread widened from **$0.02** on May 12, 2025 to **$0.06** on May 13. Median displayed depth at the best prices rose from 260 to 300 shares. At 500 ms, markouts were observable for 12 of 18 and 6 of 17 trades, respectively. At two seconds, coverage fell to 10 of 18 and 2 of 17. The dashboard reports why trades drop out. These short synthetic excerpts demonstrate measurement behavior.

## Architecture and outputs

```text
Synthetic feed or budgeted historical XNAS.ITCH MBP-1
    → validate and order by event time
    → venue books and composite best prices
    → causal rolling features → as-of trade labels and coverage
    → Parquet, offline dashboard and DuckDB notebooks
```

- **events.parquet** stores normalized timestamps, sequence identifiers, fixed-point prices and share quantities.
- **features.parquet** stores event-time spread, depth, imbalance, midpoint, microprice, signed and unknown volume, realized volatility, eligibility and sign provenance.
- **outcomes.parquet** stores effective spread and future markout in basis points. Filter by horizon and scope before aggregating.
- **quality.parquet** records gaps, stale observations, locks, crosses, zero depth and halt/resume transitions. **summary.json** contains coverage denominators and censor reasons for each symbol, session, scope and horizon with trades.
- **lineage.json** records the source manifest, event digest, rights description, seed, effective configuration, runtime and artifact digests. **profile.json** records wall-clock time by stage.

A venue book consumes its own stream. The composite requires fresh usable quotes on every declared venue and sums size at tied best prices. The event gate uses weekday US regular hours in America/New_York. Holidays, early closes, official NBBO eligibility, individual order queues and arrival-time simulation are outside the model. The replay uses in-memory event windows and reports event-weighted liquidity. See [architecture, formulas and decisions](docs/design.md) for exact units, tie ordering and recovery rules.

## Reproduce the research

Open [liquidity.ipynb](notebooks/liquidity.ipynb) or [markouts.ipynb](notebooks/markouts.ipynb) in a Python notebook environment with this project installed. Run all cells from the project or notebook directory. Each notebook reruns the checked-in fixture in a temporary directory, prints lineage, queries Parquet and shows profiling information. The tests execute the same Python cells without needing Jupyter.

```sh
python -m unittest discover -s tests -v
ruff check .
ruff format --check .
python -m pip wheel . --wheel-dir dist
python scripts/generate_fixture.py
python scripts/benchmark.py
```

The benchmark replicated the fixture across 64 independent symbol pairs, yielding 12,672 input events, 25,344 feature rows and 17,920 outcomes. One warm-up followed by five timed passes of replay plus labeling produced a median **4.256 s**, or **2,977 input events/s**, on macOS 26.5.1 arm64 with CPython 3.12.15. Input preparation, disk I/O and dashboard generation are excluded. Use each run's profile for end-to-end timing. [Recorded samples](docs/benchmark.json) · [Golden fixture results](fixtures/expected.json)

## Historical data and recovery

The separate read-only adapter requires an API key, an explicit USD estimate cap and an unused output directory. The core runtime uses DuckDB for Parquet and SQL, and standalone HTML for visualization. Credentials and licensed samples stay outside version control. Commands, data rights considerations, observable failure modes and recovery steps are in the [operator guide](docs/operations.md).
