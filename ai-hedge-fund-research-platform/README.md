# AI Hedge Fund Research Platform

Take a research brief from a cited SEC filing through a reproducible backtest, independent risk review, and a recorded human decision. The demo compares two allocations to the same hypothesis on a synthetic AAPL price tape. Everything runs locally.

## Run the demo

From this directory, use Python 3.9 or later on macOS or Linux with SQLite and an IANA time zone database. The application uses the Python standard library. It needs no package installation, credentials, or network connection.

```sh
python3 desk.py demo
```

Open `.research/dashboard.html` to compare the tickets. Expand a ticket’s filing evidence, replay ledger, reviews, or agent trace. The command also prints paths to both audit bundles. Repeating it reuses the existing tickets and preserves any recorded decision.

On a fresh journal, the reference run gives these results on $10,000 of simulated capital.

- **baseline** targets 25% exposure. It buys 24 shares, pays $5.01 in total fees, and earns $150.99 net. Peak concentration is 25.41% and maximum observed drawdown is 0.41%. Both reviewers pass it to a human.
- **concentrated** targets 75% exposure and earns $465.56 net. Peak concentration reaches 75.96% against a 40% limit. The risk gate records a rejection even though the return reviewer passes the experiment.

## Operate the desk

```sh
python3 desk.py run allocation-35 --allocation-bps 3500 --brief "Evaluate a 35% position after the FY2024 filing."
python3 desk.py resume allocation-35
python3 desk.py export allocation-35
python3 desk.py dashboard
```

After inspecting the evidence and ledger, record your own decision. Supply your name and rationale, and choose `accepted` or `rejected`. This example records a human rejection.

```sh
python3 desk.py review allocation-35 rejected --reviewer "Your name" --rationale "One filing and ten synthetic sessions are insufficient for this hypothesis."
python3 desk.py export allocation-35
python3 desk.py dashboard
```

Verify the JSON path printed by `export` with `python3 desk.py verify PATH_TO_BUNDLE`. Verification checks the event chain and reruns the completed experiment against the release’s pinned inputs. A new decision creates a new snapshot. Older exports retain their original head hash.

Use `python3 desk.py --state DIRECTORY demo` for a separate journal. Use `python3 desk.py run --help` to set UTC research and evaluation cutoffs, capital, fees, and target allocation. Ticket IDs bind to immutable requests. Use a fresh ID to change assumptions. A brief records the operator’s research question. This release supports one sales-growth hypothesis template.

## Architecture

```mermaid
flowchart LR
    T[Research ticket] --> E[As-of filing and market agents]
    E --> H[Cited hypothesis]
    H --> W[Isolated experiment worker]
    W --> R[Risk reviewer]
    W --> V[Cash benchmark reviewer]
    R --> G{Both pass?}
    V --> G
    G -->|Yes| U[Human decision]
    G -->|No| P[Policy rejection]
    U --> J[Append-only journal]
    P --> J
    J --> D[Dashboard and replayable audit bundle]
```

Each stage commits a versioned event to SQLite. Events include UTC recording time, a trace with the prior event hash, and a digest of the output. A run manifest records the template, worker source digest, seed, parameters, selected session dates, dataset digest, and cent-denominated ledger. The seed is zero because this template uses no randomness. Audit timestamps vary across journals. Evidence, ledgers and review results reproduce exactly with the same release.

## Data and assumptions

- **Filing.** The bundled filing facts reproduce Apple’s FY2024 and FY2023 net sales of 391,035 and 383,285 million USD. The summary is project-authored. The accession and statement locator travel with each citation. EDGAR’s acceptance time of November 1, 2024 at 06:01:36 Eastern corresponds to 10:01:36 UTC. [Apple FY2024 10-K, Item 8](https://www.sec.gov/Archives/edgar/data/320193/000032019324000123/aapl-20240928.htm) · [SEC filing detail](https://www.sec.gov/Archives/edgar/data/320193/000032019324000123/0000320193-24-000123-index.htm)
- **Prices.** Eleven project-authored open/close observations cover November 1–15, 2024. The first close supplies the default reference price. The remaining ten sessions form the forward replay. Price observations are synthetic. Session validation uses the explicit fixture calendar and the New York time zone across the daylight-saving transition.
- **Execution.** If reported annual sales increased, the strategy buys whole shares at the first eligible open and liquidates at the last eligible close. The purchase budget includes the entry fee. Each fill costs 10 basis points by default, rounded up to the next cent. Cash earns zero. Spreads, slippage, liquidity, corporate actions and taxes are outside the model.
- **Evaluation.** Risk independently reconstructs the trades, cash, fees and marks, checks citations and chronology, and enforces a 40% concentration cap, a 5% maximum drawdown, and a minimum 10 bps per side. Concentration and drawdown use observed opens and closes. Intraday extrema are unavailable. The evaluation reviewer requires positive realized P&L after fees. One synthetic replay supplies no estimate of predictive power.

## Build, test and measure

```sh
python3 -m unittest discover -s tests -v
python3 scripts/build.py
python3 dist/research-desk.pyz demo
python3 scripts/benchmark.py
```

The executable Python archive includes the worker, fixtures, dashboard and policy. It runs from any directory with a supported Python interpreter. The checked-in expected results are in `fixtures/expected_demo.json`. GitHub Actions installs Ruff 0.17.6 for formatting and lint checks, runs the suite, builds the archive, executes the demo and verifies its exported rejection. The application and tests have zero third-party runtime dependencies.

Ten fresh-journal trials on an Apple M5 MacBook Air (10 CPU cores), macOS 26.5.1 arm64 and Python 3.9.6 took a median **191.9 ms**, with a range of **176.7–255.6 ms**. Each trial ran both experiments, wrote the dashboard and both audit bundles, then verified both bundles with fresh worker processes. The timer excludes initial interpreter startup. This is a local fixture benchmark.

## Operating limits

The desk assumes one trusted local operator. Reviewer identity is self-attested. Hashes and replay detect changes against an expected artifact and release. Anyone with write access to the host can replace the whole journal or software. Research storage, reports and exports stay under the selected state directory. There is no broker, paper account, external model, external data adapter or live execution path.

See the [design decisions](docs/decisions.md) and [recovery guide](docs/operations.md) for the worker boundary, crash recovery, and audit handling.
