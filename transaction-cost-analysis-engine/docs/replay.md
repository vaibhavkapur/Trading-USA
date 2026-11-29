# Replay contract and operations

## Design decisions

**Local replay.** A version-1 JSON manifest identifies the dataset, source, entitlements, seed and session. The checked-in fixture uses original hand-authored quotes, trades and fills for 2025-01-06. Its seed is null because generation uses no randomness. The order window is explicit, so session calendar rules are an upstream responsibility. Use the fixture CSV headers as the input schema. Version 1 accepts USD and the exact side values BUY and SELL.

**Event-time alignment.** Quotes represent a consolidated top of book. Each symbol and timestamp identifies one quote. Multiple trade prints may share a timestamp and each contributes volume. Ties between a quote and a fill treat the quote as available. Production feeds would need sequence or receive timestamps to establish availability within ties. Sorting once per tape supports binary-search midpoint lookups. Window VWAP scans only the prints between the two located endpoints.

**Separate future observations.** Arrival midpoint and fill midpoint depend only on their respective histories. Window VWAP, residual-share opportunity cost and markouts are retrospective. The markouts table carries both the target and observed times. No cost or attribution computation reads the markouts table.

**Precision and coverage.** Decimal arithmetic uses 64-digit working precision for valuation. Serialized monetary results allow thirteen fractional places, sufficient for six-place shares times a seven-place midpoint. Ratios rounded for export use half-even rounding. A zero exposure contributes zero dollars. Missing prices on required exposure produce nulls. Independently known quantities and fees survive. Coverage counts report successful lookups over eligible lookups. The horizon lookup is eligible only for unfilled quantities.

**Publication.** The CLI stages an entire bundle in a temporary sibling directory and publishes it by directory rename on the local filesystem. Identical retries verify generated files and reuse the result. Keep report directories immutable. Every output inherits the root report schema version. The manifest of output hashes supports integrity checks.

## Investigate an unavailable metric

Open the dashboard's quality flags or filter the report's observations by order, fill and metric. Each observation records its target and observed time, benchmark value, and optional quality flag.

- `unmatched_instrument` indicates a symbol with no market series. Check the symbol mapping and source entitlement.
- `missing_quote` indicates no usable quote exists at or before the target in the supplied series. Check input coverage and timestamp offsets.
- `stale_quote` means the most recent observation exceeds the configured age. Inspect the gap and the feed clock. The comparison uses the target time for that particular metric.
- `no_window_trades` means the order window contains no trade prints for that symbol. Check the tape and horizon.
- `no_post_fill_quote` means the markout lookup found a fresh midpoint from at or before execution. Extend the market replay through the target. Stale observations receive the stale flag first.

## Recover from a rejected replay

A successful CLI run prints a JSON `report_ready` event. A rejected input or publication failure returns exit code 2 and prints a `replay_error` event on stderr. Correct the source record indicated by the message. Check duplicate parent, fill and quote keys, positive quantities, noncrossed quotes, supported currency, schema version and clock offsets. Child fills must belong to a known parent, fall inside its window and sum to at most its quantity.

When an existing report differs from the candidate output, select a new `--output` path. For filesystem errors, check the destination parent and available disk space before retrying. Preserve the old bundle for comparison. The read-only server binds to loopback and serves only the dashboard and named exports. Stop it with Ctrl-C.
