# Replay contract and operator guide

## Inputs

Version 1 input files contain whitespace-delimited rows. Blank lines and text after `#` are ignored. Identifiers use 1–40 ASCII letters, digits, hyphens or underscores. Monetary fields are integers in units of $0.0001. All sizes are whole shares.

```text
SOR_CONFIG 1
controls MAX_QUOTE_AGE_MS CHILD_TIMEOUT_MS
venue NAME SIGNED_FEE_PER_SHARE TRAVEL_MS CANCEL_MS CHILD_CLIP PROTECTED_0_OR_1
```

Declare one controls row and one row per venue. Fees can be negative. Latencies, timeouts and clips must be positive. Configure up to 60,000 ms for timing controls and up to a billion shares per parent, quote side or clip.

```text
SOR_SCENARIO 1
meta SCENARIO SEED UTC_UNIX_EPOCH_MS synthetic
parent SYMBOL buy|sell SHARES LIMIT_PRICE DEADLINE_OFFSET_MS
quote OFFSET_MS VENUE BID BID_SIZE ASK ASK_SIZE
status OFFSET_MS VENUE up|down
```

Market rows may repeat. Sort them by nondecreasing offset. The parent's arrival is offset zero. Each quote replaces both displayed sides, even after a fill. Zero size is an empty side. The parser rejects crossed individual venue snapshots. Prices must be positive. A cross between venues makes the arrival midpoint unavailable. The seed documents how the generator built the tape. The engine replays the recorded events without drawing random numbers. No exchange feed, account or data entitlement is required.

## Design decisions

**Deterministic time and terminal events.** At equal timestamps, apply market rows in file order, cancel acknowledgments in child-ID order, arrivals in child-ID order, timeouts, then the parent deadline. Route once after the batch while the parent is open. A cancel arriving with an order wins the tie. A fill exactly at timeout precedes the cancel request. A fill after the deadline can still settle if it beats an in-flight cancel. Ignore subsequent timers for a terminal child. The execution report and the venue's change in displayed size are observed together.

**Executable prices before fee ranking.** Buy children consume the ask and sell children consume the bid. A fresh, online protected venue with positive displayed side size blocks any worse raw price across all policies, including when that venue has a child outstanding. A better unprotected price can still execute. Recheck at venue arrival because quotes may have changed. Quote age equal to the maximum remains fresh. An expiry wakes the allocator when a protected quote can cease blocking another venue. An outage invalidates local liquidity. The recovered venue becomes eligible after a new snapshot.

**Conservative reservations.** Reserve the entire child quantity before routing again and keep it reserved while cancellation is pending. A fill can consume at most the child quantity still available at the venue. A partial fill and its IOC cancellation share a timestamp. At each batch boundary, filled + reserved + free equals the parent size. At termination reserved is zero. Remaining shares expire unfilled.

**Exact cost accounting.** The Rust ledger uses integer share counts and 128-bit notional and fee totals. The arrival benchmark uses the best positive-size bid and offer across online venues after offset-zero updates. Store their sum as `arrival_mid_x2`. Set the benchmark and its derived cost to JSON null if either side is missing or the combined book is crossed. With `sign` equal to +1 for buys and −1 for sells, the metric is:

```text
effective_cost_x2 = sign * (2 * notional - filled * arrival_mid_x2) + 2 * fees
effective cost in USD = effective_cost_x2 / 20000
cents per filled share = effective_cost_x2 / (200 * filled)
```

A positive cost is adverse. `fill_rate_ppm` is the filled fraction scaled by 1,000,000 and rounded down. The comparison script reports percentages from exact share counts. The per-share measure requires a benchmark and at least one fill.

## Failure handling

- An invalid record, unknown venue, unreadable file or unsupported version exits nonzero with a diagnostic on stderr. Inputs are parsed before any audit rows are emitted. Correct the input and replay the same command.
- For a short fill, inspect `decision.reason`, `reject`, `ioc_cancel`, `cancel_request`, `cancel_ack` and the final `balance`. A completed replay can legitimately fill zero. Replaying the same tape reproduces that outcome.
- A stale quote or an offline venue excludes that liquidity. The simulator waits for another eligible venue or a fresh market event until the deadline. A rejected child releases only its own shares.
- A stream without a terminal `metrics` row is incomplete. Check process exit status and rerun into a new output file. Each invocation starts from a fresh ledger.
- The committed `fixtures/expected.json` contains versioned metrics and SHA-256 digests of the complete UTF-8 JSONL audit for each reference replay. Review routing and ledger changes before updating these regression expectations.
