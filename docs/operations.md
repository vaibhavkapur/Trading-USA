# Operator guide

## Inputs and outputs

Run commands from the project directory. Use `python3 run.py COMMAND --help` for supported arguments. The replay and benchmark commands write JSON to standard output. The demo prints the output path. Replay completion and input/output errors appear as JSON records on standard error. Dashboards are built in memory and replaced atomically after a successful replay. Re-running the same version and inputs produces the same financial values and evidence.

Keep the dashboard with its original relative fixture paths to retain click-through access to source files. Its evidence excerpts, charts and selector are embedded in the generated HTML. Without JavaScript all event sections remain readable.

## Optional licensed consensus

Supply a version 1 JSON file with `--consensus PATH` only for data you are entitled to use. Keep licensed files and reports containing their values outside version control. The adapter reads local files and requires no endpoint, key or service account.

The top-level object contains integer `schema_version` equal to 1, boolean `entitled` equal to true and an `estimates` array. Each row requires the following fields.

- `ticker` and `period` identify the issuer and fiscal quarter, for example ALDR and FY2025 Q3.
- `metric`, `basis` and `unit` must be revenue, GAAP and USD respectively.
- `value` is a decimal string in whole-dollar units. `provider` identifies its source.
- `as_of` is the instant the estimate was available to the subscriber, with a UTC offset.

The adapter selects the most recent matching row strictly before the original release. A forecast published at the release instant is ineligible. Amendments keep the original cutoff. The report records the estimate, provider, timestamp and actual-minus-estimate difference. Multiple rows for one ticker, quarter and instant are ambiguous and reject the file. The entitlement flag records the caller's assertion.

## Diagnose and recover

- **Exit 0** indicates a successful run. An empty event list means the requested cutoff precedes any visible release. The default event list contains original 8-K releases. Add `--include-amendments` to see separate amendment snapshots.
- **Exit 1 from the benchmark** identifies a disagreement with the labels. Compare the extraction and cited-extraction counts. Inspect the corresponding row and gold context. Correct the parser or a verified annotation and rerun. Missing and excess predictions affect recall and precision.
- **Exit 2** indicates invalid inputs, invocation or output. The error identifies the affected manifest, accession or path where available. Check schema version, filing order, amendment references, timestamp offsets, row anchors, duration, scale, basis and numeric syntax. Restore the source or correct the input and rerun the same command. An invalid future document can be isolated with an earlier cutoff.
- **Unavailable values** carry a reason or an alert. Check for a missing comparable period, unsupported guidance, absent consensus or a nonpositive growth denominator.
- **Narrative conflicts** retain both the management claim and the numeric evidence. Inspect all cited rows. The financial table supplies the comparison and the conflicting text remains visible.
