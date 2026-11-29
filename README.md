# Statistical Arbitrage Platform

Run a reproducible US-equity pairs experiment on 400 synthetic trading sessions. The demo selects a pair using only formation data, compares a z-score strategy with a ridge entry filter, and writes every pair decision and daily ledger entry to a local report.

## Run

From the project directory, use Python 3.12 and uv. The first setup downloads pinned packages. All subsequent research runs operate offline.

```sh
uv sync --locked
uv run --offline --no-sync statarb
```

The command prints all 16 trials and writes `runs/report.json`. For a different configuration or report location, use `statarb --config path/to/settings.json --fixtures fixtures --output runs/experiment.json` inside the environment. Set `ridge_enabled` to false for a baseline-only run. The console entry point resolves its default input paths from the current directory.

```sh
uv run --no-sync pytest -q
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv build
uv run --no-sync python scripts/benchmark.py
```

## Architecture

```mermaid
flowchart LR
    A[Verified synthetic session tape] --> B[Formation-close universe]
    B --> C[Return correlation and Engle–Granger screen]
    C --> D[Frozen hedge and rolling spread score]
    D --> E[Baseline or training-only ridge filter]
    E --> F[Next-close two-leg replay]
    F --> G[Validation and final holdout report]
```

The first eligible pair is the one with the lowest accepted cointegration p-value after correction for all snapshot pairs. A fold can remain in cash. Fitting and selection use an initial 160-session window, rolled forward by 60 sessions each time. The next 60 sessions supply the evaluation period. Three validation periods determine the strategy for the fourth period. Each period starts with $100,000 and ends flat. The model uses one-session-delayed execution, whole shares, a $10,000 gross sizing budget and a 1% volume participation cap on each leg.

## Measured results

Both strategies selected ALFA/BRAV in all four folds. The ridge filter produced the same fills as the baseline. The two strategies tied at **$142.63 cumulative validation net P&L**, so the prespecified tie-break selected the baseline. Nominal-cost validation P&L was $49.20, −$7.57 and $101.00 in chronological order. Tripling fees, slippage and borrow produced a loss in every period.

Example output for the final 60 sessions, in USD:

```text
holdout 4 | formation 2023-09-21..2024-05-09 | evaluation 2024-05-10..2024-08-06
  baseline 1x  gross $140.87  net $88.19  drawdown $38.01
  baseline 3x  gross $140.87  net $-17.11  drawdown $61.53
  ridge    1x  gross $140.87  net $88.19  drawdown $38.01
  ridge    3x  gross $140.87  net $-17.11  drawdown $61.53
```

The baseline entered nine positions in the holdout and traded $86,557.63 of two-sided notional. Fees were $8.68, modeled slippage was $34.62 and borrow was $9.38. Peak absolute signed exposure was $74.78. A five-session block bootstrap placed the central 95% interval for total net P&L at **−$16.10 to $191.60**. In the second validation period, the first 25 sessions in the fast regime lost $21.14 and the subsequent 35 in the persistent regime earned $13.57. These small samples come from a single generated path.

Three fresh CLI processes on macOS 26.5.1, Apple arm64, CPython 3.12.15 took 5.107, 2.924 and 3.658 seconds. The **3.658-second median** includes imports, input verification, all 16 trials, bootstrap and JSON publication. It excludes installation.

## Data and limitations

The tape uses seed 71203 and contains a planted cointegrated pair, correlated and independent stochastic trends, an IPO, a terminal delisting and a two-for-one split. The manifest pins its SHA-256 digest. To reproduce it, run `uv run --no-sync python scripts/generate_fixture.py`. The tests compare the generated files byte-for-byte and the full CLI trial metrics against the committed expectations.

Liquidity sizing uses past volume. Execution uses a daily close and a cap based on that day's full volume, which approximates the liquidity available for a closing fill. The fixture supports integer forward splits, assumes zero dividends, a fixed borrow rate and an available short locate. The simulator omits queue dynamics, calibrated market impact, financing interest and margin calls. Its results describe this synthetic experiment only.

An earlier budget-only sizing experiment failed its mandatory liquidation on May 9. The revised experiment includes that window in validation and evaluates the final holdout on a subsequent extension of the same generator. The design notes document the failed trial, execution rules and recovery procedures.

- [Detailed methodology and operator guide](docs/design.md)
- [Checked-in experiment settings](config/demo.json)
- [Fixture manifest](fixtures/manifest.json)
- [Expected trial metrics](fixtures/expected.json)
