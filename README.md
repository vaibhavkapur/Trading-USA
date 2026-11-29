# AI Financial Research Agent

Generate a dated company brief from SEC filings. Each business or risk statement cites a passage. Each revenue comparison cites two XBRL facts with their units, fiscal periods and filing acceptance times. The CLI, JSON export and FastAPI service share the same point-in-time research code.

## Run the offline demo

From this project directory, install the pinned dependencies once. Python 3.9 or later is required. The demo and default tests then run locally without credentials or network access.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.lock
python -m pip install --no-index --no-deps --no-build-isolation .
./scripts/demo.sh
./scripts/demo.sh --company AAPL
```

The default Meridian Optics example uses synthetic filings. Its March 15, 2024 brief reports USD 100 million and USD 120 million for consecutive fiscal years. The June 4 amendment reduces the second figure to USD 118 million. Replaying the earlier cutoff still returns 20.00% growth.

The Apple example uses short original paraphrases and transcribed annual figures from its 2024 Form 10-K. As of November 1, 2024 at 12:00 UTC, the comparison is USD 383.285 billion to USD 391.035 billion, a 2.02% increase. Apple’s fiscal 2023 had 53 weeks and fiscal 2024 had 52. The exported calculation compares reported totals without a week-count adjustment. [Generated Apple brief](docs/apple-brief.md) · [Apple 2024 Form 10-K, Items 1, 1A and 8](https://www.sec.gov/Archives/edgar/data/320193/000032019324000123/aapl-20240928.htm) · [SEC filing detail and acceptance time](https://www.sec.gov/Archives/edgar/data/320193/000032019324000123/0000320193-24-000123-index.htm)

## Query, export and verify

```sh
filing-research search MRDN 'Which vendor exposure is disclosed?' --as-of 2024-03-15T23:59:59Z
filing-research fact MRDN us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax \
  --start 2023-01-01 --end 2023-12-31 --unit USD --as-of 2024-06-04T14:05:00Z
filing-research report AAPL --as-of 2024-11-01T12:00:00Z --format json --output .research/apple.json
filing-research validate AAPL .research/apple.json --as-of 2024-11-01T12:00:00Z
uvicorn filing_research.api:app --host 127.0.0.1
```

The service exposes GET endpoints `/v1/reports/{company}`, `/v1/search/{company}` and `/v1/facts/{company}`. Open `http://127.0.0.1:8000/docs` for the parameters. Each request requires an offset-aware `as_of` timestamp. A company may be specified by ticker or CIK. A missing fact returns JSON null, a search without matches returns an empty list, and an incomplete brief names its missing evidence.

## Architecture

```mermaid
flowchart LR
    A[Ticker or CIK] --> B[SEC GET client and SQLite cache]
    B --> C[Versioned snapshot]
    D[Packaged offline fixtures] --> C
    C --> E[HTML sections and accession-linked XBRL facts]
    E --> F[Point-in-time index]
    F --> G[Ranked passages and comparable annual facts]
    G --> H[Deterministic or local model selection]
    H --> I[Citation and arithmetic validation]
    I --> J[Markdown brief or JSON API]
```

The reader normalizes SEC timestamps to UTC. It applies the acceptance cutoff before building term statistics, selecting passages or resolving facts. Full-year revenue must use the same consolidated concept and unit across contiguous fiscal years of 350–380 days. The comparison uses the newest annual end in the selected corpus. The latest available disclosure of an exact period takes precedence. A 10-K/A can update an individual fact while earlier evidence continues to support an unchanged period.

The search index combines BM25 scores with a small hand-written synonym vocabulary. For briefs, it selects from the latest eligible filing containing each requested section. The writer copies selected passages and computes comparisons with decimal arithmetic. The validator reconstructs claims and source metadata from the cutoff index before export. [Architecture decisions and limits](docs/design.md)

## Optional integrations

**SEC ingestion.** Set `SEC_USER_AGENT` to your actual organization and contact email. The bounded sync reads the SEC ticker map, recent submissions, primary filing HTML and consolidated Company Facts. The snapshot below covers up to six eligible filings from the recent submissions window at the specified cutoff. Use a cutoff within the available window.

```sh
export SEC_USER_AGENT='Your organization research-contact@your-domain.example'
filing-research sync AAPL --as-of 2026-11-01T12:00:00Z --limit 6 --output .research/aapl-snapshot.json
filing-research report AAPL --snapshot .research/aapl-snapshot.json --as-of 2026-11-01T12:00:00Z
```

The API can serve the same file when started with `RESEARCH_SNAPSHOT=.research/aapl-snapshot.json`. Run one downloader at a time. The client permits up to four requests per second per process, uses contact identification, and retries transient failures up to two times. SEC fair-access limits apply across clients and machines. [SEC EDGAR APIs](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) · [SEC fair access](https://www.sec.gov/about/developer-resources)

**Local model.** With Ollama already running and a model installed, pass `--model MODEL` to `demo` or `report`. The request goes to the loopback chat endpoint. The model chooses a candidate evidence ID or abstains. It has no tools, network actions or control over figures. The deterministic path requires no model. [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs)

## Tests and measured results

```sh
ruff format --check src tests scripts
ruff check src tests scripts
python -m build --no-isolation
python -m pytest -q -rs
python scripts/evaluate.py --runs 100
```

The labeled evaluation passed **12/12** cases across two snapshots. Eight cases check top-ranked passages or abstention. Four check annual comparisons, source values and unit availability. The median synthetic brief took **0.87 ms** across 100 in-process runs on arm64 macOS, CPython 3.9.6. Timing includes local file reading, parsing, indexing, generation, validation and JSON serialization with a warm filesystem cache. This small, hand-labeled regression set measures fixture behavior. General filing coverage and model quality remain unmeasured. [Evaluation cases](fixtures/questions.json)

CI installs the lockfile, checks formatting and lint, builds and installs a wheel, runs the tests and evaluation, and compares the installed CLI’s output against the committed golden file from outside the checkout. Optional SEC and Ollama smoke tests require explicit environment settings. [Failure recovery and integration checks](docs/operations.md)
