# Earnings Analysis Agent

Replay two quarterly earnings releases for Alder Instruments, a fictional June-year-end manufacturer. Select a release in the dashboard to see what a reader could have known at publication. Each reported change links to the underlying table rows or management statement.

## Run the demo

From this directory, run the following command with Python 3.9 or later. The runtime uses only the standard library.

```sh
python3 run.py demo
```

Open **build/dashboard.html** in a browser. The report starts on FY2025 Q3. Use the release selector to revisit FY2025 Q2. Numbered links open evidence excerpts. Each excerpt also links to its local source document. All computations and views work offline.

```sh
# Reconstruct the first release at its acceptance instant
python3 run.py replay --as-of 2025-02-04T21:05:00Z

# Include the separate February amendment in the dashboard
python3 run.py demo --include-amendments --output build/with-amendment.html

# Emit the versioned JSON history or run the held-out benchmark
python3 run.py replay
python3 run.py benchmark
```

## What the replay shows

The February 8-K originally reported **$120m revenue and $16m operating income**. The February 18 amendment revised those figures to $118m and $15m. The original dashboard snapshot retains the February 4 figures.

At the May release, revenue reached **$132m**, up $14m sequentially and $32m year over year. Operating income reached **$19m**, derived from $32m year-to-date income less the amended $13m prior cumulative value. The operating income bridge reconciles $15m opening income, $14m higher revenue and a −$10m contribution from higher implied costs. Operating margin reached **14.39%**, up **1.68 percentage points** sequentially.

GAAP diluted EPS rose from **$1.05** on the comparable share basis to **$1.26**. Management raised its FY2025 GAAP revenue range from $500–520m to $510–530m. Its assertion of a sequential revenue decline conflicts with the cited figures. Quarterly revenue consensus appears as **unavailable** in the default demo.

## Architecture

```mermaid
flowchart LR
  M[Timestamped filing index] --> P[Read 8-K exhibits and 10-Q tables]
  P --> H[Versioned fiscal-quarter history]
  H --> C[Quarter alignment and variance calculations]
  E[Optional local consensus snapshot] --> C
  C --> R[Cited event report]
  R --> J[JSON replay]
  R --> D[Offline HTML dashboard]
```

The six replay documents and their manifest live in `fixtures/replay/`. The manifest defines the issuer, fiscal year end, publication instants, provenance and amendment chain. The held-out Meridian Components dataset lives in a separate directory and is read only by the benchmark or an explicit fixture override. The datasets are hand-authored and deterministic.

## Verification and build

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 scripts/build.py
python3 build/earnings.pyz benchmark
python3 build/earnings.pyz demo
```

The build produces a relocatable Python zipapp and sibling fixture directory. Move both together. The CLI accepts `--fixtures DIRECTORY` for an alternative manifest and documents. GitHub Actions installs the pinned development linter, checks formatting and lint, runs the tests, builds the zipapp and executes the packaged benchmark and demo. To reproduce the static checks locally, install `ruff==0.17.6` into a development environment and run `ruff format --check .` and `ruff check .`.

## Measured extraction quality

The held-out set contains two synthetic filings with **eight actuals and one guidance range**. Its labels are independently specified in `fixtures/holdout/labels.json`. The extractor has no access to the labels. The benchmark scores exact multiset matches on filing, metric, basis, fiscal period, duration, unit, share index and numeric values. Its stricter score also requires the labeled source anchor, context and quote.

Both extraction and cited extraction matched **9 of 9 expected and 9 of 9 predicted**, yielding 100% precision and recall on this fixture set. A regression test moves a source anchor and verifies that the cited score drops. Median extraction time across 50 in-process runs was **0.386 ms** on an arm64 Mac with CPython 3.9.6. Timing covers reading and parsing both source documents and materializing predictions. Label loading, scoring, interpreter startup and rendering are outside the timer.

## Scope and operating assumptions

- The parser supports the documented synthetic XHTML tables, calendar-month fiscal quarters and a small English guidance and commentary grammar. Real EDGAR HTML, inline XBRL, 52/53-week years and arbitrary language require separate evaluation.
- Each filing is a full statement snapshot for one issuer and quarter. The most recently accepted snapshot for that quarter supplies subsequent comparisons. Separate GAAP and non-GAAP series retain their reported basis.
- Presentation scales apply to dollar amounts. EPS uses USD per diluted share and an explicit cumulative split index. Money arithmetic uses decimal values. JSON serializes amounts as decimal strings.
- The bridge measures an accounting identity. Identifying causal changes in prices, volumes or cost categories requires additional disclosure.
- The optional consensus adapter reads a local, user-entitled file. The core demo uses no credentials, market feeds or network requests.

See [design decisions and extraction rules](docs/design.md) and the [operator guide and consensus contract](docs/operations.md).
