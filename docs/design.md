# Replay design and measurements

```mermaid
flowchart LR
  F[Synthetic JSONL] --> D[Version and checksum validation]
  H[Historical XNAS.ITCH MBP-1] --> A[Cost check and schema decoder] --> D
  D --> E[Event-time ordering]
  E --> B[Venue books and observed composite]
  B --> W[Rolling features]
  W --> T[Trade labels and coverage]
  E --> P[Normalized Parquet]
  W --> P
  T --> P
  P --> N[DuckDB research notebooks]
  W --> R[Session dashboard]
  T --> R
```

## Contracts and ordering

Schema v1 stores UTC nanosecond integers in `ts_event` and `ts_recv`. The first clock places the event in the reconstructed market timeline. The second is capture time. Equal event timestamps use capture timestamp, venue and normalized sequence as tie breakers. This establishes a deterministic historical order. Receive-time replay would be needed to simulate when a subscriber learned each fact.

An event carries an instrument, venue, sequence, kind and payload. Quotes replace the entire L1 bid, ask and both sizes. Trades carry a price, share count and aggressor side. The control kinds are `halt`, `resume` and `gap`. Input prices have nine decimal places in USD, encoded as integers. Normalized Parquet retains integer prices, sizes, timestamps and source sequences. Derived prices, ratios and basis points use double precision.

Session assignment uses America/New_York and starts fresh at the first event of each symbol and local date. The weekday regular-hours gate handles DST through the IANA timezone database. Holidays, half days, auction conditions and overnight trading require a separately curated calendar and event classification. Supply full regular trading days or excerpts from them.

A scope row represents the state immediately after consuming an event. A standalone trade leaves the book unchanged. The source venue and sequence identify the triggering event even on composite rows. For licensed MBP-1 we retain the venue sequence separately, assign a unique ordinal to each normalized part and consume the attached BBO for a Trade before the print. A flagged unreliable book emits a gap and suppresses its snapshot. Filtered venue sequences can legitimately skip numbers.

## Book eligibility

- A local snapshot with positive displayed sizes and prices is usable until its configured age is exceeded. A locked quote has zero spread and remains usable. A crossed or one-sided book produces null quote metrics.
- A missing synthetic sequence invalidates the book at detection. The next full snapshot can restore it, including a snapshot carried by the detecting event. During halts, quotes are ignored. Resume waits for a fresh snapshot.
- A multi-venue dataset also emits `COMPOSITE`. It requires a valid, fresh book on **every declared venue**. Its bid is the highest bid and its ask is the lowest ask. Sizes aggregate only at the corresponding best price. Freshness expires with the oldest contributor, including venues away from the best. A cross between venues invalidates the composite.
- Rolling estimates restart on an interruption or recovery. An epoch identifies a continuous valid segment. Quality rows report observed transitions and gap counts. Staleness arising between messages is evaluated at the exact target time for labels and logged on subsequent event observation. The quality log counts observations of problems rather than outage duration.

## Features

For bid and ask prices `b, a` and their sizes `B, A`, depth is `B+A`, quoted spread is `a-b`, imbalance is `(B-A)/(B+A)`, midpoint is `(a+b)/2` and microprice is `(a*B+b*A)/(B+A)`.

Buy and sell signs are +1 and −1. Feed sides take priority. An unknown side is inferred from a price strictly above or below the eligible reference midpoint. Midpoint trades and missing references leave the side unknown. Inference is scope-specific. Rolling signed volume sums classified shares with their signs. Unknown shares are reported separately. Feed-signed trades can still be counted during an invalid book interval.

The rolling interval is open on the left and closed on the right. Realized volatility is the square root of the sum of squared consecutive quote-mid log returns with both observations inside the window and continuous segment. It is unannualized. Fewer than two eligible quote observations yield null. Liquidity distributions give each eligible event observation equal weight. A composite and its constituent venues have different event clocks.

## Outcomes

For aggressor sign `s`, execution price `P`, entry midpoint `M` and horizon midpoint `H`, effective spread is `2*s*(P-M)/M*10000` bp. Markout is `s*(H-P)/M*10000` bp. Positive markout favors the aggressor. Both use entry mid as the denominator.

A backward as-of search finds the last observed book state at or before the horizon, including same-timestamp updates in deterministic order. The target must fit inside the source observation span. Composite targets use the earliest last observation among contributing venues. Freshness and segment continuity must hold through the target. A later quote beyond the target cannot supply a missing midpoint. Effective spread remains available for a valid entry even when the horizon is censored.

Outputs include one reason per trade/scope/horizon, applying entry eligibility, sign, observation end, horizon eligibility, freshness and continuity in that order. Coverage counts labeled trades divided by all trades in that group. Each trade appears once per horizon and reference scope. Select one horizon before aggregating effective spreads.

## Implementation decisions

1. Full MBP-like snapshots keep recovery auditable. Order-level MBO reconstruction, queue position, odd-lot eligibility and official national best quotes are outside the model.
2. Python maintains a deque for each rolling window and a sorted per-scope timeline for horizon lookup. This small-window research implementation materializes each dataset in memory. Causal features and future labels live in separate tables.
3. DuckDB provides typed Parquet output and notebook SQL using one runtime dependency. The dashboard embeds its charts and controls in HTML and runs offline. Each completed run records the input checksum, generator or vendor request, settings, runtime and output checksums. Wall-clock timings deliberately vary.
