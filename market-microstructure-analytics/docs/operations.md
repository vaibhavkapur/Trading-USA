# Running and recovering a replay

The CLI prints a JSON completion record with an output directory or a failure record on stderr with a nonzero exit. Files are staged beside the destination and published together. An existing run directory is preserved. Omit `--out` on replay to get a fresh timestamped directory.

- **Checksum or schema failure.** Regenerate synthetic fixtures with `python scripts/generate_fixture.py` or restore the matching original dataset and manifest. A line number identifies malformed event records. Unsupported versions, empty inputs, out-of-session events and duplicate/regressing contiguous sequences reject the run.
- **Missing or stale market state.** Inspect `quality.parquet`, `features.status` and `outcomes.reason`. A reliable two-sided snapshot restores quote eligibility after a gap, cross, zero depth or stale interval. A halt requires a resume and a snapshot. Short coverage is a valid research result. Extending the observation window with genuine data can resolve right censoring.
- **Write failure.** Correct disk space or permissions and rerun to a new destination. Ordinary exceptions clean up staging. A process killed during a write may leave a hidden `.replay-*` directory beside the target.
- **Missing credentials, denied access or excessive estimate.** Offline replay needs no key. For licensed history, confirm the account has access to the named dataset and the intended use and jurisdiction, review applicable charges and pass a per-request budget. An unavailable or invalid estimate rejects the download. A retry is a new request with a new estimate. The provider determines actual billing.
- **Private research.** Keep credentials in the environment and licensed inputs and derived reports in a private location. The example uses the ignored `private/` directory. Redistribution of any licensed output requires the applicable rights.

## Historical adapter

The adapter supports one raw symbol, XNAS.ITCH MBP-1 and up to ten minutes in the supported regular session. It uses the v0 historical metadata and timeseries endpoints over HTTPS. The same dataset, symbol, schema and interval are used for the estimate and fetch. Range boundaries are inclusive start and exclusive end in capture time, as specified by Databento for MBP-1. The decoder retains event time for replay. No account-wide budget or exchange status subscription is modeled.

Once the environment contains an authorized `DATABENTO_API_KEY`, this example permits only a zero-dollar estimate.

```sh
microstructure fetch --symbol AAPL --start 2025-05-12T13:30:00Z \
  --end 2025-05-12T13:30:01Z --budget-usd 0 --out private/aapl-input
microstructure replay --dataset private/aapl-input --out private/aapl-replay
```

The suite uses synthetic transport responses for the budget and decoder checks. A separate historical smoke test requires `RUN_DATABENTO_SMOKE=1` and a key. It defaults to a USD 0 estimate cap and reads `DATABENTO_BUDGET_USD` for an explicitly chosen alternative. Normal CI leaves it skipped.

The source field definitions, aggressor convention, flags, historical request behavior and licensing options are documented by the provider. [MBP-1 schema](https://databento.com/docs/schemas/mbp-1) · [Event flags and actions](https://databento.com/docs/conventions/common-fields-enums-types) · [Cost estimate](https://databento.com/docs/api-historical/metadata/metadata-get-cost) · [Historical range](https://databento.com/docs/api-historical/timeseries/timeseries-get-range) · [Licensing and pricing](https://databento.com/pricing/)
