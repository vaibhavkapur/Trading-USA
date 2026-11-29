# Replay contracts and execution assumptions

## Inputs

The version-1 examples in [the mandate](../config/demo.json) and [the tape](../fixtures/session.json) are complete input files. Prices, fees and impact use integer USD mills (1,000 mills = $1). Sizes are integer shares, participation and urgency use basis points (10,000 = 100%). Persistent inputs, native output events and reports carry a schema version. The Python reader rejects unknown fields, duplicate keys, unsupported versions and out-of-range values.

A mandate identifies a parent, a symbol, a side, a UTC arrival and a duration in slots. A positive `limit_mills` caps the effective buy price or floors the effective sell price, before fees. A JSON `null` limit selects a market order. `ttl_slots` sets child lifetime. `max_quote_age_s` sets the maximum permitted age of the supplied quote. `cap_bps` applies to the whole parent per bucket. `pov_bps` controls the POV target and `urgency_bps` applies to TWAP. VWAP requires one nonnegative historical weight per mandate slot, a positive total and a profile timestamp strictly before arrival. TWAP and POV can run with both profile fields set to null.

The tape supplies symbol, source, optional generator seed, bucket width, explicit session close and ordered records. Each record gives the ending UTC second, closing bid and ask, bucket tape VWAP, printed shares, age in seconds of the closing quote, and boolean halt and kill flags. Slot zero is a snapshot with zero prints. A zero-volume bucket uses zero for its tape price. A halted bucket represents a whole suspended interval with zero prints. Stale quote data and valid tape volume may coexist. Bid and ask remain required on suspended intervals and can carry the last observed quote with its true age. The arbitrary symbol SYNX and its prices, volumes and profile were authored for this project. They have no upstream market-data entitlement or random seed.

The fixture starts at 09:30 New York time on February 3, 2025, and gives the regular 16:00 close as 21:00 UTC. Each supplied close and the arrival must align with the slot grid. For another session the data author supplies its actual UTC close, including early closes. A replay stops at the earlier of mandate expiry and session close. Valid later tape records stay outside the execution and benchmark horizon. The original mandate horizon remains the basis for TWAP and profile weights if the session closes early.

## Event order

1. Advance the integer clock. Reject a repeated, backward or off-grid time. A jump cancels existing children, skips matching across the missing interval, and emits a gap. Keep only the reported bucket's realized volume.
2. Apply kill, halt and freshness checks. These controls cancel outstanding children immediately, before matching. A halt or stale quote prevents new releases until a fresh tradable record arrives. A kill disables releases for the rest of the window.
3. On a continuous tradable interval, match children released on earlier boundaries in submission order. The shared capacity is `floor(bucket.volume * cap_bps / 10000)`. Buy executions use ask plus fixed impact, sells use bid minus fixed impact. Both market and limit children can partially fill. Unused participation capacity expires at each close.
4. A child old enough to expire sends a cancel request after matching. On the following valid bucket it can fill once more before the venue acknowledges the remainder. Reservations persist through this race. At the terminal boundary the venue matches eligible children, then immediately cancels every remainder.
5. Record the deficit against the cumulative target due at this close. Then consume the newly observed tape volume and compute the target for the next close. Release `max(0, target - filled - pending)` shares if trading is enabled. Emit parent progress even when no fills occur. At every observation, `filled + pending + available = parent quantity`.

TWAP starts from `base = floor(quantity * (slot + 1) / duration_slots)` and adds `floor((quantity - base) * urgency_bps / 10000)`. VWAP uses `floor(quantity * cumulative_profile_weight / total_weight)`. POV uses `min(quantity, floor(observed_volume * pov_bps / 10000))`. For a clock jump, a timed schedule still has an elapsed-time target. POV keeps its previously known target through the unobserved interval. The final progress record retains the last target used for release. Missed-close counts cover only observed closes. The report also gives a separate missing-bucket count.

## Cost ledger

Define direction as +1 for buys and −1 for sells. The arrival and terminal marks are the respective fresh, tradable midpoints. Market VWAP divides total tape notional by total printed shares across the entire execution window. All strategies use the same window, including after an early fill or kill.

- Executed shortfall equals direction times (fill notional minus filled shares times arrival), plus fees.
- Opportunity cost equals direction times unfilled shares times (terminal midpoint minus arrival).
- Implementation shortfall adds executed shortfall and opportunity cost. Modeled impact equals impact per share times executed quantity. Adding impact again would double-count it.
- Slippage in basis points equals direction times (average fill price minus reference price) divided by reference price, multiplied by 10,000. With zero fills, both slippage values are unavailable.
- Zero total volume or a clock gap makes full-window market VWAP unavailable. A stale or halted arrival makes the arrival benchmark unavailable. A stale terminal midpoint makes the opportunity cost of a nonzero residual unavailable.

C++ keeps bounded 64-bit integers. The report computes ratios and midpoints with exact rational arithmetic and rounds decimal presentation using round-half-even. The maximum parent size is 100 million shares across 10,000 slots. Each bucket can print up to one billion shares. Price and profile limits bound every native multiplication.

## Design decisions

**Use a versioned local CLI.** Python owns file parsing, provenance and reporting. C++ owns the clock, typed domain objects, integer scheduler, venue and reservations. A fresh native process per strategy makes replay retries independent. Small JSON fixtures make individual events and expected output reviewable. The runtime uses standard libraries, so a clean offline build needs no package registry, RPC service, Parquet engine or test-framework download.

**Separate decisions from subsequent liquidity.** Slot zero can submit but cannot fill. The current close supplies execution capacity to already-reserved children. Its tape volume becomes observable to the next release decision. This convention introduces a one-bucket lag for POV and avoids future-volume leakage. Closing quotes stand in for executable prices within each bucket. The model provides no inference about queue placement, intrabar prices or nonlinear impact.

**Use one deterministic cancellation race.** A one-bucket acknowledgement delay makes a fill after a cancellation request reproducible. Hard controls and the terminal boundary take precedence. Bucket events have a total order and the system processes one parent on one fictional venue per run.

## Native wire version 1

The supported user interface is the JSON replay CLI. Internally it translates each valid pair of files to the following whitespace-separated records. The header contains the literal `EMS1`, followed by side, strategy, parent shares, mandate slots, actual horizon, cap bps, POV bps, urgency bps, TTL slots, maximum quote age, impact mills, fee mills, limit mills (zero for market), profile length and that many weights. Each subsequent line contains slot, bid, ask, tape VWAP, volume, quote age, halt and kill. Flags use zero or one. Native output is one JSON object per line. The Python adapter discards partial native output if the process returns a failure.
