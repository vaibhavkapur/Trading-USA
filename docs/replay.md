# Replay contracts and recovery

## Storage and wire formats

A v1 tape starts with a JSON object containing `schema_version`, `venue`, `product`, `source`, `regime`, `tick_usd`, `lot_btc`, `entitlement` and `seed`. Each subsequent line contains `ts_ms` (UTC epoch milliseconds) and either a venue `frame` or a `disconnect` marker. Live capture stores the original JSON text in `frame` to preserve decimal precision. Authored fixtures can embed a JSON object. Receive times must be nondecreasing. Equal timestamps retain file order.

The Python decoder produces typed `BookUpdate` and `Trade` events. Prices and sizes must be exact multiples of the session grid. Rust receives a header and one line per normalized event:

```text
v1 POLICY QUEUE HALF_SPREAD_TICKS SKEW_TICKS_AT_LIMIT ORDER_LOTS CAP_LOTS CANCEL_MS
TS book BID_PRICE:LOTS,... ASK_PRICE:LOTS,...
TS trade MAKER_SIDE PRICE_TICKS LOTS [EXCHANGE_TS_MS]
TS reset REASON
TS clock
```

`book` carries the best ten visible levels per side, or all available levels on a thinner book. Venue deltas are absolute sizes. A zero removes a level. Every frame is validated before its events are released. A snapshot replaces stored depth. `B` denotes a resting bid and `A` a resting ask. Coinbase market trades carry the maker side, and Kraken trades identify the aggressor. Public prints must carry a UTC execution timestamp. A batched print executed before an order entered cannot deplete its queue or fill it. The authored tapes use receive time as execution time. Trade snapshots are historical and do not trigger fills.

The core models `QuoteIntent`, `SimOrder`, `QueueEstimate` and signed `Inventory`. Each output row includes version, UTC time and event kind. Local order IDs increase within a run. Fill rows include the execution price, executed lots, remaining quantity ahead, post-fill position and whether cancellation was pending. The Python `Fill` contract feeds `PnLAttribution`. USD amounts in the exported ledger use decimal strings. A missing markout is null. Consumers can join marks and fills by session, policy, queue model and event order.

## Design decisions

1. **Separate normalization, matching and accounting.** Python preserves original Kraken decimals for checksums and handles analytics. Rust consumes bounded integer fields through a small text protocol. The two processes build and run without third-party dependencies. The controller holds normalized events and results in memory for short sessions.
2. **Model limited queue information explicitly.** Conservative orders join behind displayed size only. The model charges eligible print volume against queue ahead even on a trade-through, caps fills by the remaining print and order sizes, and leaves queue position unchanged on depth cancellations. At most one order per side can be active. Moving the book alone cannot produce a fill.
3. **Use observable midpoint marks.** FIFO matching supports long-to-short and short-to-long reversals. Net PnL equals realized gross plus unrealized minus fees. Horizon marks use the latest healthy midpoint at or before the target in the same continuous segment. A missing future horizon, stale mark or intervening reset censors the observation. Negative signed markouts quantify adverse selection on this tape.
4. **Keep capture separate from replay.** The fixed subscription allowlist contains public book, trade and Coinbase heartbeat channels. Capture writes to an exclusively created file. A replay validates the capture again. Generated report directories appear after the entire run succeeds. Live capture files may contain a valid prefix after interruption.

## Operator recovery

- **Coinbase sequence gap, duplicate sequence or disconnect.** The decoder tracks each subscribed data channel separately. A gap invalidates the book and simulated working orders. Capture reconnects and resubscribes. Replay waits for a fresh level-2 snapshot. A delta cannot initialize a book. [Coinbase public endpoints](https://docs.cdp.coinbase.com/coinbase-app/advanced-trade-apis/websocket/websocket-endpoints) · [Level 2](https://docs.cdp.coinbase.com/api-reference/advanced-trade-api/websocket/level2) · [Market trades](https://docs.cdp.coinbase.com/api-reference/advanced-trade-api/websocket/market-trades)
- **Kraken checksum mismatch.** The decoder applies the full message, truncates to depth ten, then validates CRC32 over asks followed by bids using the venue's decimal representation. It clears state on failure. Check the raw decimal tokens and ensure the subscription is WebSocket v2 before replaying from a new snapshot. [Kraken book checksum](https://docs.kraken.com/exchange/guides/websockets/book-checksum-v2) · [Kraken trade semantics](https://docs.kraken.com/exchange/api-reference/spot-websocket-v2/trade)
- **Stale feed, bad grid, empty or crossed book.** Look for `reset` rows and the report's reason counts. Heartbeats and prints do not refresh book age. With the default configuration a gap exceeding 2,000 ms invalidates the book. Check session tick/lot metadata for an `off_grid_or_out_of_range` error. Only a healthy new snapshot resumes quoting. A capture logs reconnection reasons on stderr and retries with bounded exponential backoff until its deadline.
- **No valid snapshot, regressing timestamp, malformed envelope or unsupported version.** The CLI emits a structured error and exits nonzero. Inspect the identified input, preserve the original and recapture if necessary. The replay never substitutes a synthetic session after a capture failure.
- **Missing optional package or occupied destination.** Install the matching requirements file in the active Python 3.12 environment or choose a fresh output path. The default demo only needs Python and Rust. A skipped public smoke test indicates that no network test was requested.
