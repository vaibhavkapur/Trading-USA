# Architecture and decisions

```mermaid
flowchart LR
    A[Versioned strategy and execution settings] --> L[Run launcher]
    B[Synthetic dataset and provenance] --> L
    L --> R[Decimal fixture replay]
    L --> Q[Pinned local LEAN container]
    Q --> N[UTC fills and close equity]
    R --> N
    N --> M[Metrics and matched buy-and-hold benchmark]
    M --> S[Atomic filesystem registry]
    S --> V[Inspect, compare and reproduce]
    W[Walk-forward selector] --> L
```

## Engine boundaries

The fixture runner makes each accounting rule inspectable on 19 synthetic sessions. The native adapter writes raw US equity minute ZIPs and local map and factor files into a temporary directory. It copies strategy settings and shared decision code into a read-only algorithm mount. Only the first and last regular minute have trades. Fill-forward is disabled. The pinned container uses its bundled exchange metadata and LEAN's equity subscription, order events, holdings and portfolio valuation. The adapter checks that every expected close arrived. Selecting LEAN requires that engine to succeed.

The exporter builds LEAN equity factors from each effective split or dividend and the preceding session's raw close. LEAN adjusts the account holdings and dividend cash. The strategy rebases its trailing closes only upon the split-occurred event. Delisting is a contractual fixture settlement. At the effective close, the algorithm reads that day's settlement, redeems the position into the LEAN cash book and emits a separately labeled ledger entry. The action never submits a market order. For a shorter comparison, the supplied smoke configuration terminates on December 5 before the actions.


## Registry and reproducibility

The CLI and a filesystem registry keep the core runnable with only the Python standard library. This workload has three demonstration strategies and needs direct access to individual ledgers. The registry uses one directory per SHA-256 digest of the run specification. The specification includes hashes of the canonical JSON dataset and settings, shared strategy source, engine and evaluator code, plus engine version and seed. For LEAN, the code fingerprint also covers its algorithm, adapter and immutable image lock. The strategies are deterministic and consume no random draws.

The registry stages complete bundles on the same filesystem and renames a directory into place. Concurrent identical launches verify the winning bundle. A divergent regenerated result produces a failure. Registry scans ignore temporary staging directories. The manifest stores artifact checksums; `reproduce` verifies them, executes again, and compares the resulting manifest byte for byte. Published artifacts omit wall-clock timestamps so replay is stable. The dataset contains session dates and the recorded ledger contains UTC event timestamps.

## Evaluation scope

The runner is single-symbol, long-only and unlevered. It starts each evaluation in cash. A trailing mean includes the current close. Moving average goes long above that mean. Mean reversion enters below the configured discount to the mean and exits at or above the mean. Buy-and-hold enters after the first evaluated close. All use the same execution costs and signal clock. A target is resized only on an entry or exit.

For each walk-forward fold, the launcher physically truncates the candidate input before the held-out interval. Selection maximizes training net return with a deterministic tie break. The next interval starts a fresh ledger and receives earlier prices solely for indicator warm-up. Later folds can train on earlier completed test intervals. Each test session is scored at most once. Only full test intervals are scored. The report includes the unused tail, candidate scores, selected parameter and immutable test run ID. The study enforces its total training-evaluation budget before publishing runs.
