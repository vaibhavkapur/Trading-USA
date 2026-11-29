# Design decisions and operations

## Replay storage and serving

The JSON fixture and policy are the durable inputs. DuckDB runs a window query over observations already received at each contract's cutoff. Every replay starts with a fresh in-memory database. Decimal midpoint arithmetic and scoring operate on the selected typed records. The fixture size allows this single-process implementation to avoid database migrations, a separate service or a dataframe dependency.

A validated report supplies both the API and the dashboard. An installed wheel includes the fixture, policy and UI assets. Plotly is embedded from the locked local distribution. The HTML file can be inspected offline and the API can be restarted to load a different input. Each successful export atomically replaces the target HTML file.

## Timing and interpretation

The v1 fixture models the published close time as known in advance and treats the resolution timestamp as the instant the result became known. It supports one terminal resolution per contract. Historical revisions to rules, close times or settlements require a versioned event history before those markets can be evaluated fairly. Quotes carry independent observation and receipt times. A late receipt after the forecast cutoff cannot enter that forecast.

Quoted prices are descriptive. A midpoint from a shallow book can be sensitive to a single order. The program exposes that midpoint, applies the configured quality thresholds, and reports both coverage denominators so that selection effects are visible. The history charts connect sampled observations; prices between observations are unknown. The book models a single displayed level on each side. Cumulative volume contains no execution prices or trade-by-trade attribution.

Consistency compares simultaneous forecast cutoffs for explicitly declared exhaustive and exclusive groups. Every component must have a usable book at that cutoff. A difference in quote observation times within the permitted freshness window can affect the result. Correctness of event grouping is a catalog assumption. A source-matched settlement can still contain a source error.

## Recovery

- **Rejected replay.** CLI failures emit a JSON error record to stderr and a nonzero exit code. Correct the named schema field, reference, timezone, amount or source and rerun. Preserve the original data and use a separate output path when investigating. An existing dashboard survives failed validation.
- **Missing forecasts or scores.** Check the cutoff, close, receipt and resolution timestamps and the contract's warnings. An empty eligible sample returns null scores. Inspect raw inputs and policy before interpreting coverage.
- **Contradictory settlements.** More than one YES, or a completed set of all NOs in an exhaustive group, rejects evaluation. Check the event definition and source bulletin.
- **Catalog throttling.** The adapter retries a 429 at most twice using an integer Retry-After up to 30 seconds or exponential backoff if absent. Date-form, long or invalid headers stop the run. Wait for the exchange's retry window before rerunning.
- **Network, permission or schema failure.** The catalog command fails on redirects, HTTP errors, repeated cursors or malformed fields. Check demo availability, current terms, endpoint documentation and series identifier. A valid empty page means the query returned zero matching contracts. The offline replay remains independently available.
- **Interrupted export.** Run the same command again. Only a completed temporary file replaces the destination. Inspect the emitted output path and the report's dataset digest to identify the run.

## External data scope

Remote catalog reads are opt-in and ephemeral. The catalog response cannot supply historical quote receipt times or reliable settlement provenance. It is a separate v1 interface and cannot enter the synthetic calibration sample. Local evaluations use no account, brokerage, market subscription or credentials.
