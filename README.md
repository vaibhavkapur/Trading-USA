# Prediction Market Analytics

Replay binary event contracts, inspect liquidity at a fixed forecast horizon, and compare price-implied probabilities with settled outcomes. The default run uses 59 synthetic quote snapshots for 10 contracts across three events. It produces a self-contained interactive HTML file that opens without a server or internet connection.

## Run the demo

Use Python 3.12 and uv. Install the locked environment once from this directory. CI uses uv 0.13.10. Dependency installation needs network access or a populated package cache.

```sh
uv sync --locked
./scripts/demo.sh
```

Open `output/dashboard.html` in a browser. Select a contract to inspect its YES midpoint history, bid–ask interval, cutoff, settlement rule and liquidity warnings. Filter the observation table to inspect excluded contracts. The reliability chart compares the average midpoint and the fraction of YES outcomes within each populated bin.

```sh
uv run --locked market-lab report
uv run --locked market-lab serve --port 8000
```

The local service binds to `127.0.0.1`. Open `http://127.0.0.1:8000/` for the dashboard, `/api/v1/report` for the versioned JSON report, or `/api/v1/markets/N-MILD` for one market. Unknown tickers receive HTTP 404. The OpenAPI schema is available at `/openapi.json`. Use `--fixture PATH` and `--config PATH` on any replay command to analyze another v1 input.

## Replay results

Seven contracts have a determinate settlement. Four passed the liquidity checks, giving **40% catalog coverage** and **57.14% coverage of determinate settlements**. One contract each was excluded for thin depth, stale quotes, an empty book, a void outcome, an ambiguous outcome and an outstanding settlement.

The four scored YES probabilities were 0.14, 0.57, 0.37 and 0.73, with realized outcomes of NO, YES, NO and YES. The equally weighted **Brier score is 0.103575** and **natural-log loss is 0.372422**. Four bins contain one observation each. These synthetic observations exercise the scoring path. They provide too little evidence to estimate real-world forecast quality.

The three north-station contracts cover mutually exclusive and exhaustive temperature ranges. Their combined YES bids total USD 1.05 and asks total USD 1.11 at the cutoff. The interval excludes their guaranteed combined payout of USD 1.00. This diagnostic ignores fees, execution, queue position and cross-market latency. The other two events contain overlapping contracts and have no sum-to-one check.

## Architecture

```mermaid
flowchart LR
    A[Versioned synthetic catalog, quotes and resolutions] --> B[Validate identities, sources and units]
    B --> C[DuckDB point-in-time selection]
    C --> D[Midpoints and liquidity warnings]
    D --> E[Settlement evaluation and cross-market checks]
    E --> F[Versioned report]
    F --> G[Offline Plotly dashboard]
    F --> H[Local FastAPI service]
    J[Opt-in Kalshi demo catalog GET] --> K[Separate timestamped catalog result]
```

### Measurement conventions

- Each binary side pays USD 1 per winning contract and zero on a loss. Quantities may be fractional. Void and ambiguous resolutions have undefined payout in this model. Contract rules identify the settlement source.
- The forecast cutoff is scheduled close minus 60 minutes. Both the quote timestamp and its first receipt must be at or before cutoff. The newest eligible observation wins, with receipt time breaking ties. A contract already resolved by cutoff has no forecast. Evaluation sees resolutions only through the replay's as-of time. Later pre-close quotes remain visible in history to distinguish the saved forecast from subsequent market movement.
- The midpoint of the YES bid and ask gives the price-implied probability for this USD 1 payout convention. The NO midpoint is its complement. Depth means displayed contracts at each best price. Volume is the snapshot's cumulative traded contracts and is read once at cutoff. The fixture models trade activity through these cumulative snapshots.
- An absent side has a null price and zero size. A price of zero with positive size is valid. Empty, missing and one-sided books have undefined midpoints. Crossed books, conflicting identities and mismatched settlement sources reject the input. Thin, wide or stale two-sided books retain their descriptive midpoint and carry warnings that exclude them from scoring.
- The checked-in policy requires quote age at most 15 minutes, at least 10 contracts per side and a spread at most USD 0.10. Every forecast retains all applicable warnings. Exclusion counts assign one primary reason per contract, checking settlement status first.
- Calibration uses one eligible observation per contract. Brier is the mean of `(p - y)²`. Log loss averages the negative natural log of the probability assigned to the realized outcome, floored at 1e-15. Bins are left-closed and right-open, with 1 included in the final bin. Empty bins have null statistics.
- Replay inputs, policy, reports and adapter responses are schema v1. UTC instants carry offsets. Prices and quantities serialize as decimal strings. Input provenance records authorship, entitlements and a null seed for the hand-authored fixture. Each report carries its input SHA-256 and effective policy.

## Optional Kalshi demo catalog

```sh
uv run --locked market-lab demo-catalog KXHIGHNY --max-pages 2
```

This explicit command sends anonymous GET requests to the fixed demo v2 markets endpoint. It accepts a series identifier, follows cursors and returns a continuation cursor if its page budget is exhausted. Pass that token with `--cursor` to continue. Results include observation time, endpoint provenance, market close/update times and stale or closed states. A market metadata update older than 24 hours is flagged. Catalog freshness cannot establish quote age or reconstruct a historical forecast.

The documented public market-data endpoints permit unauthenticated reads. The demo environment has its own endpoint and limits can differ for anonymous requests. The adapter has no key configuration or order interface. Review the applicable agreement, location restrictions, market-data fees and usage rights before enabling remote access. An anonymous one-page demo request was verified during implementation. Individual entitlement and fee terms depend on the intended use. The distributed demo contains original synthetic data only. [Public market data](https://docs.kalshi.com/getting_started/quick_start_market_data) · [Demo environment](https://docs.kalshi.com/getting_started/demo_env) · [Market schema and pagination](https://docs.kalshi.com/api-reference/market/get-markets) · [Rate limits](https://docs.kalshi.com/getting_started/rate_limits) · [Developer agreement](https://kalshi.com/developer-agreement) · [Member agreement](https://kalshi.com/regulatory/agreement)

## Verification and benchmark

```sh
uv run --locked ruff format --check src tests scripts
uv run --locked ruff check src tests scripts
uv run --locked python -m unittest discover -s tests -v
uv build --no-build-isolation
uv run --locked python scripts/benchmark.py
```

Offline tests cover payout/complement invariants, quote timing, early settlement, price endpoints, empty samples, malformed inputs, pagination, throttling, source validation, consistency checks, FastAPI reads and the generated HTML report. The full replay is compared with the committed [expected output](fixtures/expected.json). The optional remote smoke test runs only when explicitly enabled with `KALSHI_DEMO_SMOKE=1`.

On an arm64 Mac running macOS 26.5.1 and CPython 3.12.15, 20 local runs of the fixture-to-report path after one warmup measured a **1,266.85 ms median** (376.21–2,832.38 ms). Each run parsed both inputs, opened an in-memory DuckDB connection, selected quotes and constructed the validated report. The timing excludes interpreter startup, HTML rendering and network access. This small replay benchmarks local reproducibility and provides no throughput target.

See the [design decisions and operator guide](docs/operations.md) for failure handling, recovery and scope.
