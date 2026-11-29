# Quantitative Backtesting Platform

Run reproducible US equity experiments on a small synthetic dataset. The CLI launches buy-and-hold, moving-average and mean-reversion strategies, saves their fills and equity curves, compares them with a cost-matched benchmark and reproduces results from archived inputs.

## Run the offline demo

From this directory, use Python 3.9+ with system IANA time zone data.

```sh
./scripts/demo.sh
```

The demo runs three strategies on 19 exchange sessions, prints the net-return and drawdown comparison, and reruns buy-and-hold from its saved configuration. Look under the printed manifest path for the inputs, fills, daily equity, benchmark, metrics and Markdown report. The demo requires no package installation or credentials.

```sh
export PYTHONPATH=src
python3 -m quantbt run --config config/strategy.json --dataset fixtures/dataset.json
python3 -m quantbt list
python3 -m quantbt inspect RUN_ID
python3 -m quantbt reproduce RUN_ID
python3 -m quantbt walk-forward --train 7 --test 4 --lookbacks 2 3 4 --budget 9
```

Replace `RUN_ID` with a full ID printed by the demo or registry. Use `--store PATH` before the subcommand to choose a different registry. `python3 -m pip install .` also installs the `quantbt` entry point. Default config and fixture paths are relative to the working directory.

## Recorded fixture results

Starting from USD 10,000.00, with a USD 1.00 fee per fill and 5 basis points of adverse slippage, the committed November 18–December 13, 2024 scenario produces the following results.

- **Buy-and-hold** returned **+2.8810%** with an **8.4921%** maximum drawdown.
- **Moving average** returned **+1.6577%** with a **2.9380%** maximum drawdown.
- **Mean reversion** returned **−2.3347%** with a **7.7945%** maximum drawdown.

Full expected metrics are in [the regression fixture](fixtures/expected-metrics.json). These numbers describe one constructed price path.

## Strategy clock and metrics

- The fixture calendar covers regular New York sessions in the stated date range, Thanksgiving closure and the November 29 early close. A close signal can first fill at 09:31 exchange time on the next session, using the opening minute's synthetic price. Equity is marked at the session close. Persistent timestamps are UTC.
- The ledger uses whole shares and decimal USD. Buy prices round adverse slippage to cents using half-up rounding, as do sell prices. Before the opening fill, an effective integer forward split multiplies existing shares and rebases trailing prices. A cash dividend credits holders entering that session, per post-split share. A delisting redeems remaining shares at the stated cash value at the final close, free of fees. Unfilled end-of-window signals expire.
- Daily simple returns include the first close relative to starting cash. Sharpe uses a zero risk-free rate, sample standard deviation and √252 annualization. An undefined Sharpe is JSON null. Maximum drawdown is the largest positive peak-to-trough loss, including the starting balance as a peak. Turnover is gross discretionary traded notional divided by mean closing equity over the window. It excludes forced delisting redemption. Excess return subtracts buy-and-hold net return over identical dates, capital and costs.
- Walk-forward uses expanding training windows and disjoint test periods, each with a fresh account. Earlier data can warm the indicators. The default study evaluates nine training candidates and three held-out winners. Each candidate and winner has an archived configuration and result.

## Run QuantConnect LEAN locally

Install Docker and pull the exact multi-architecture image once. The image is large. Subsequent backtests run with networking disabled. The adapter invokes the LEAN launcher directly and needs no CLI account. QuantConnect's separate LEAN CLI workflow requires a paid-tier organization for local backtests. [QuantConnect local backtesting guide](https://www.quantconnect.com/docs/v2/lean-cli/backtesting/deployment) · [LEAN source](https://github.com/QuantConnect/Lean)

```sh
export PYTHONPATH=src
docker pull "$(python3 -c 'import json; print(json.load(open("src/quantbt/lean.lock.json"))["image"])')"
python3 -m quantbt run --engine lean --config config/lean-smoke.json
python3 -m quantbt demo --engine lean
QUANTBT_TEST_LEAN=1 python3 -m unittest discover -s tests -p test_workflow.py -v
```

The smoke configuration covers the first 13 sessions. The native demo uses all 19, including the split, dividend and terminal cash redemption. LEAN applies equity factor-file events to holdings and cash. The algorithm books the fixture's delisting settlement at its effective close. The integration test compares every native fill and daily balance to fixture replay for all three strategies. The manifest records the engine used. Select `--engine lean` on the walk-forward command to use LEAN for both parameter selection and held-out evaluation.

## Build and verify

Use Python 3.12 for the pinned development tools.

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 -m pip install ruff==0.17.6 hatchling==1.33.0
ruff format --check .
ruff check .
python3 -m hatchling build
python3 scripts/benchmark.py
```

CI builds a wheel and source distribution, installs the wheel, checks formatting and lint, runs the test suite, then exercises the demo and walk-forward commands. The native integration test is opt-in. The timing script measures ten fresh-store demo subprocesses, each including interpreter startup, three runs, report publication and one verified reproduction. On an ARM64 Mac running macOS 26.5.1 and CPython 3.9.6, the median was **69.6 ms** across ten trials (64.7–82.0 ms). This measures the fixture workflow, including local filesystem I/O.

## Scope and design

The CLI and content-addressed filesystem registry keep this single-machine experiment usable offline. The fixtures model two observations per session on one symbol. Volume, order queues, partial fills, borrowing, taxes, dividend reinvestment, reverse splits and arbitrary exchange calendars are outside the model. The measured returns and annualized statistics on a short synthetic series do not establish strategy performance on real markets.

Read the [architecture diagram and decisions](docs/architecture.md) and the [operator recovery guide](docs/operations.md).
