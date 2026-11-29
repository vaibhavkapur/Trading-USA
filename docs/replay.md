# Replay contract and recovery

## Input and session policy

Each file holds one session. Every payload has an unsigned big-endian 16-bit byte length. The payload starts with the ITCH type, locate, tracking number and six-byte local timestamp. The final two bytes are a zero length. Any bytes after that marker fail validation. Exact sizes are enforced before field reads. Only O (start) through C (end) sessions are accepted, with any intermediate S/Q/M/E system events in order. The short synthetic workload may omit intermediate system events. Directory records must precede use of a stock. Stock symbols and MPIDs accept printable ASCII with right padding removed. Displayed updates require positive quantities. The decoder validates the fields it consumes.

The decoder length-checks and counts these known messages whose payload details do not change displayed size or price:

- H trading action, Y Reg SHO, L participant position.
- V/W market-wide circuit breaker levels/status, K IPO quoting update, J LULD collar, h operational halt.
- I net order imbalance, N retail price improvement, O direct listing price discovery.

Unsupported type bytes or wrong lengths are fatal. Trading-status flags and reference prices from the skipped messages are unavailable in quote output.

## TSV version 1

The first line is `itch-replay<TAB>1`. Event rows begin with kind, one-based frame ordinal, exchange timestamp in ns, ITCH type and locate. The remaining columns depend on kind.

- `session` gives the system-event code. `directory` gives the symbol.
- `top` gives symbol, best bid price, bid shares, best ask price, ask shares. An empty side is a dash price with zero shares. A row follows every displayed mutation, including mutations away from the best price.
- `trade` gives symbol, shares, price and match ID. `break` gives symbol and original match ID. The trade row projections omit other wire fields. Consumers that need a complete trade ledger must also process displayed executions and their print flags.
- `checkpoint` gives the accepted frame count, file byte count including the terminator, active order count, skipped count, file hash and state hash. This verification record is emitted at successful completion. Resumption begins from the file start.

Both fingerprints use FNV-1a 64, lowercase zero-padded hexadecimal. Hash the file bytes in order. For state, write each stock as `stock<TAB>locate<TAB>symbol<LF>` in ascending locate order. Then process bids followed by asks for that stock, each in ascending price order. Write the queue in arrival order as `side<TAB>price<TAB>ref<TAB>remaining<TAB>mpid<LF>`. Numbers use unsigned decimal ASCII. An unattributed order has an empty final field. This encoding excludes local pointers and hash-table iteration order.

## Failures and recovery

1. Stream into a temporary destination. Publish the result only after a zero exit and a final checkpoint. The program can emit rows for the valid prefix of a failed capture.
2. On a data error the CLI exits 1 and writes a TSV diagnostic to stderr using `error  1  reason  ordinal  offset`. Offset is the zero-based byte offset of the offending frame's length prefix. A missing terminator points to the next expected prefix, and a failed end-of-file verification points to the terminator. CLI usage and I/O errors use exit 2 for invalid arguments, open failures or output failures. A source read failure during replay is a located replay error.
3. For `truncated_length`, `truncated_payload`, `missing_terminator` or `trailing_data`, recover a complete copy from the source. For `unknown_type` or `incorrect_length`, verify the feed revision and framing. For `unknown_order`, `order_locate_mismatch`, `excess_reduction` or `invalid_session_transition`, verify the session origin and continuity.
4. BinaryFILE has implicit ordering. The internal tracking field cannot reveal an omitted whole frame. Use a trusted capture manifest or original file digest when available. `--expect-hash HEX16` checks a known FNV fingerprint and rejects even a structurally valid file with a missing frame. Use a cryptographic digest separately for authenticity or adversarial integrity.
5. Discard provisional output and replay the recovered session from byte zero. Do not scan forward for plausible length prefixes or fabricate missed orders. A live adapter would need transport sequence tracking, gap fill or an authoritative snapshot tied to a sequence number before publishing again.

## Implementation decisions

**Historical file boundary.** Streaming reads keep memory independent of capture length. The 50-byte payload bound is the maximum known pinned message length. A schema change requires an explicit decoder change. External feeds and accounts play no part in the tests.

**Order representation.** An active reference index resolves updates. Sorted price maps expose both best quotes cheaply. Each level has a 64-bit total and a linked queue with stable iterators for removing a specific order. A partial reduction retains queue position. Replacement appends under the new reference and inherits the old MPID. The index enforces uniqueness among active references. It retains no full-day tombstone or trade-match history.

**Snapshots and verification.** File order is authoritative when timestamps coincide. Raw exchange timestamps preserve the precision available from a file without a session date. The final canonical hash includes every open order across both sides and all price levels. The reference book rebuilds level totals by scanning the order map, providing an independent comparison for the incremental implementation.

**Offline tests.** The default test executables use CTest and the standard library in place of a downloadable Catch2 package. The separate Clang fuzz target instruments the decoder and replay implementation with ASan and UBSan. The benchmark alone retains the corpus and decoded variants in memory to time stages independently.
