# Running and recovering experiments

Run commands from the project root. Standard output carries the result JSON. Standard error carries registry events or an experiment failure and the CLI returns a nonzero status on failure. Keep the full run ID when comparing or reproducing results.

- **Invalid inputs.** Inspect the field named in the error. Use schema version 1, decimal strings for USD, positive raw prices and one chronological row per regular session in the finite calendar. The engine rejects unknown fields, missing sessions, duplicate JSON keys and rows after delisting. Correct the source and launch a new run.
- **Run outside data coverage.** Select a start and end that exist in the fixture. Warm-up uses available earlier sessions. The strategies that require a mean wait for a full lookback.
- **Cash and fees.** If starting cash cannot buy one share after costs, the account stays flat and can try again after another close signal. An exit whose proceeds and existing cash cannot pay the fee fails the run.
- **Interrupted writes.** A failed computation publishes no run. Retry the original command. A process killed during publication can leave a hidden staging directory. Inspect it after all writers have stopped. Registry readers ignore it.
- **Integrity failure.** Preserve the affected run for inspection. Restore its intact archive from backup or choose a fresh store using `--store`. Restore the code revision that produced the run before reproducing it. Checksums detect accidental edits. The local registry assumes a trusted writable filesystem.
- **LEAN unavailable.** Start Docker, pull the exact image reference from the lock and rerun the native command. Native factor export requires dividends below the previous close and separate dates for dividends and splits. The exporter rejects unsupported combinations before starting Docker. Inspect the launcher diagnostic if LEAN rejects a job. Successful native runs use an isolated network and read-only inputs.
- **Search budget exceeded.** Reduce the number of lookbacks or folds, or set an explicit sufficient budget. Each candidate in each fold costs one training evaluation. One additional fixed-parameter test run per fold is reported separately.

The dataset is hand-authored and carries its synthetic provenance and reuse permission in `fixtures/dataset.json`. No market-data account, API key, live order route or account configuration is used.
