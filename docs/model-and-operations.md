# Model decisions and operations

## Quote and basket contracts

Version 1 uses JSON objects with an integer `schema_version`. The feed declares a synthetic source, entitlements and seed. The report also carries the software version, exact settings and SHA-256 hashes of the input bytes. Prices and dollar amounts serialize as decimal strings. Requested and filled quantities are signed whole shares. Quote sizes are unsigned shares. All time comparisons use UTC with microsecond resolution. Input stamps accept seconds, milliseconds or microseconds and end in `Z`.

A frame is a complete snapshot of the available book. Replay selects the latest frame at or before the requested time. Missing symbols within a frame remain missing. Each effective forward split multiplies the constituent shares per unit. A post-split valuation requires prices published on the new share basis. Snapshots within an episode must have strictly increasing timestamps.

For each ETF share, the indicative bid is (basket cash + sum of constituent bid × shares per unit) / ETF unit shares. The ask uses the constituent asks. The midpoint is the mean of these bounds. A decision requires every leg, including the ETF, to meet the configured maximum age and timestamp skew.

## Execution and accounting

A premium suggests buying the basket and selling the ETF. A discount reverses those legs. The decision clock checks borrow eligibility for each short and sufficient displayed size for every leg. The engine estimates one whole unit using executable touches, signed slippage, commissions, carry and one conversion fee. Estimated net must be strictly positive. Carry at decision time uses the entire remaining episode as a conservative holding period.

At arrival, the engine rechecks the basket version, fresh quotes and full-unit economics for the original direction. Each IOC leg then fills up to the available touch size. This choice deliberately exposes quantity risk if depth disappears in transit. A buy executes at ask × (1 + slippage bps / 10,000). A sell executes at bid × (1 − slippage bps / 10,000). Modeled slippage is a per-share impact adjustment. Hedge notional sums the absolute constituent fill-price notionals for the planned unit.

The entry ledger debits signed fill principal and fees. Borrow applies to absolute short principal and funding applies to long principal, both from entry to close using elapsed time on an ACT/365 basis. Short-sale proceeds receive no financing credit. Carry charges round half-even to a microdollar. The rates are illustrative constants.

At close, a complete creation exchanges stock and the cash component for ETF shares to cover the ETF short. Redemption exchanges ETF shares for stock and cash. The ledger charges the fixed conversion fee once per completed unit. The close book must pass the same freshness checks as the entry book. Each trial reconciles:

```text
ending equity = cash + sum(remaining shares × closing midpoint)
ending equity = market move + conversion value
                − spread − slippage − commissions − borrow − funding − conversion fee
```

Market move uses actual filled shares and split-adjusted price changes. Conversion value measures the mark-to-market effect of exchanging the unit at basket terms. The residual in each stock is its held shares plus the ETF position’s signed look-through shares. Gross tracking exposure sums absolute residuals valued at closing midpoints. Hedge tracking P&L weights split-adjusted stock price changes by the corresponding residuals. It measures the dollar effect of imperfect hedging over this episode and is already contained in market move.

## Design decisions

- **Decimal ledger and standard-library replay.** Integer shares and decimal prices keep cash identities inspectable. The small authored fixture fits in memory. Static HTML and native disclosure controls keep charting and audit inspection available offline.
- **Independent, deterministic trials.** Separate decision, arrival and close clocks isolate execution latency, stale quotes and hedge risk. The fixture models displayed liquidity once per opportunity. Cross-trial inventory, shared capital limits, queue position, auctions, holidays, taxes, dividends, reverse splits and stock lending recalls are outside version 1.
- **Hypothetical conversion.** One complete unit can exchange at specified basket terms at close. Actual creation-unit sizes, eligibility, settlement dates, collateral and fund-specific fees require additional data. The partial-basket trial holds residual shares through the final mark.

## Operator guide

- **Input error / exit 2.** Read the JSON error on stderr. Check the schema version, UTC format, quote ordering, sizes, prices, episode windows and config types. The input files and the report are local synthetic data.
- **Decision rejects.** Check the attempt’s stage, status and detail. For `stale_quote`, `timestamp_skew`, `missing_quote`, `future_quote` or `pre_split_quote`, inspect the named book and source timestamps. Correct the authored input and replay. The engine never fills through failed freshness checks.
- **Execution rejects.** `cost_exceeds_edge`, `borrow_unavailable` and `insufficient_depth` identify the decision constraint. `basket_changed`, `edge_lost`, `no_liquidity` and `arrival_after_window` describe an invalidated attempt. Zero-filled legs carry zero principal and commission.
- **Partial fill.** Inspect signed fills, closing positions and hedge tracking P&L. The simulator leaves the partial unit open. A final book that cannot value open positions stops publication of the run.
- **Output recovery.** A successful command prints `replay_complete` and its absolute output directory. Publication stages both artifacts and renames the directory atomically. Repeated runs reuse matching contents. If an existing result has been edited, retain it and choose another `--output` directory.

The project CI checks formatting and lint with Ruff 0.17.6, regenerates the fixture, runs the suite and exercises an installed wheel on Python 3.9 and 3.12.
