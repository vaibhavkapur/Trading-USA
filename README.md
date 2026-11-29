# AI Portfolio Manager

Review a proposed rebalance for a synthetic USD portfolio, compare three allocation strategies and approve an exact basket of local paper trades. The dashboard shows the exposures, orders, fees and historical scenarios used in the decision.

## Run the demo

From this directory, use Python 3.12 and uv. The first sync installs the locked packages. The default demo and subsequent approvals run offline.

```sh
uv sync --locked --no-editable
.venv/bin/portfolio demo
```

Open `runs/review.html` in a browser. Expand **Compare target weights** and the historical windows to compare equal weight, minimum variance and risk budget. The CLI also prints the proposal as JSON. To fill it, review the orders, copy the full proposal hash, and run the following within 15 minutes. Replace both placeholders.

```sh
.venv/bin/portfolio approve 'FULL_REVIEWED_HASH' --reviewer 'YOUR_NAME'
.venv/bin/portfolio trace
```

Approval and execution share a single database transaction. The receipt shows each fill, closing cash and drift. Running the default demo again uses the updated holdings. For an independent replay, supply a new ledger path. Global options precede the command.

```sh
.venv/bin/portfolio --db runs/benchmark.sqlite demo --method equal_weight --dashboard runs/benchmark.html
.venv/bin/portfolio --db runs/benchmark.sqlite trace
```

## What the fixture demonstrates

Three fictional assets start near equal weight at the last historical mark. The next synthetic mark moves equal-weight benchmark drift from **0.12% to 5.95%** and crosses the 3.50% trigger. The marked account is worth **$10,728.00**. On these holdings, the constrained targets and executable one-way turnover are:

| Strategy | EQTY | BOND | REAL | Cash | Estimated annual volatility | Turnover | Fee |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Equal weight | 31.33% | 31.33% | 31.33% | 6.00% | 9.14% | 6.99% | $1.35 |
| Minimum variance | 33.07% | 45.00% | 15.93% | 6.00% | 6.70% | 17.82% | $3.74 |
| Risk budget | 27.26% | 45.00% | 21.74% | 6.00% | 6.86% | 17.84% | $3.74 |

The minimum-variance proposal sells 4 EQTY at $125.00 and 18.095 REAL at $78.00, then buys 38.663 BOND at $47.00. On approval, the paper ledger records $690.50900 in cash and $10,724.26 in NAV. Maximum drift from the minimum-variance target falls from 16.96% to 0.44%. The HTML is a snapshot at review time. The trace records subsequent approvals, fills, rejections and drift measurements.

## Architecture

```mermaid
flowchart LR
  M[Versioned prices + holdings] --> O[Shrunk covariance + optimizer]
  P[Investment policy] --> O
  O --> T[Target weights]
  T --> D[Drift + lot sizing]
  D --> R[Hashed proposal + projected ledger]
  R --> V[Dashboard + grounded explanation]
  V --> H[Reviewer approves hash]
  H --> G[Recompute basket + risk gate]
  G --> S[Atomic SQLite paper fills]
  S --> A[Post-fill drift + event trace]
  S --> O
```

- **Inputs.** The [market fixture](fixtures/market.json) contains 37 generated weekday marks, one replay snapshot, source, entitlement statement and seed 15. The fictitious calendar uses 16:00 UTC ticks. The following shock mark is excluded from covariance estimation. The [policy](config/policy.json) fixes a 6% target cash sleeve, a 5% minimum cash balance and a 25% one-way turnover limit.
- **Construction.** The optimizer assumes zero expected excess returns. It annualizes the sample covariance of 36 simple returns by 252, shrinks 30% toward the diagonal and adds a positive ridge. Equal weight is the benchmark. Risk budgeting first solves for 40% EQTY, 30% BOND and 30% REAL contributions, then projects the reference weights into the feasible set. Binding caps can change realized risk contributions. Minimum variance directly minimizes the estimated quadratic risk at the same cash target.
- **Execution.** Decimal USD ledgers preserve fractional-share notional precision. Each fill incurs 10 basis points rounded up to the next cent. EQTY trades in whole shares, BOND and REAL in 0.001-share lots. Order sizing reserves a conservative fee allowance, then rounds final holdings down. The gate checks allowable symbols, lots, quotes, fees, long-only positions, net-of-fees caps, cash and turnover. Turnover is the larger of buys and sells divided by initial NAV.
- **Approval.** SHA-256 binds the UTC expiry, method, source, policy, starting portfolio, trades and projection. Changed inputs or an expired approval require a new review. A repeated successful approval returns its original receipt. The trust boundary is a single local operator with filesystem access. The reviewer name is self-reported.
- **Explanations.** The default renderer describes the computed objective, weights, drift, fees, volatility and turnover. With a locally installed Ollama model, pass `demo --model MODEL_NAME` to prioritize those facts using a structured response. Every displayed claim comes from the reviewed proposal. Invalid responses produce an explicit error. The only model endpoint is loopback. [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs)

## Evaluation and checks

```sh
.venv/bin/python scripts/evaluate.py --repeats 30
.venv/bin/pytest -q -rs
.venv/bin/ruff format --check src tests scripts
.venv/bin/ruff check src tests scripts
uv build
```

The evaluation replays three disjoint 12-return windows on each rounded basket. Gross return is mark-to-market P&L divided by starting NAV. Net return subtracts the entry fees once. For March 7–25, 2025, the minimum-variance basket returned **+0.758% gross** and **+0.723% net** in the synthetic scenario. The same data inform covariance and the scenarios, so these results provide in-sample sensitivity analysis.

Moving shrinkage from 0% to 100% moved the minimum-variance EQTY target from 33.60% to 32.16%. BOND remained at its 45% cap. On macOS arm64, Python 3.12.15, NumPy 2.5.5 and SciPy 1.18.1, median warmed allocation times over 30 solves per method were **3.18 ms equal weight**, **3.01 ms minimum variance** and **3.12 ms risk budget**. Timings include the feasibility solve and exclude price loading, covariance estimation, disk I/O and rendering.

[Golden outputs](fixtures/expected.json) cover allocations, execution costs, closing holdings and gross/net historical returns. Tests also cover missing quotes, singular covariance, changing holdings, binding constraints, stale approvals, concurrent duplicates and rollback on a mid-fill storage fault. The live local-model test requires an explicitly exported `PORTFOLIO_TEST_MODEL`. The suite exercises the model-response boundary with a test double by default. After editing source, repeat the non-editable sync with `--reinstall-package offline-portfolio-manager` before testing the installed CLI.

## Scope and operations

The adapter fills every approved order in one batch at the frozen fixture marks. There is no broker connection, market impact, spread, settlement delay, corporate action, tax model or authentication service. Market timestamps belong to the replay. Approval expiry uses the current UTC clock. The dashboard is a local read-only HTML file. See the [design decisions and recovery guide](docs/operations.md) for the implementation trade-offs and explicit failure paths.
