# Operating the local simulator

## Inspect a run

Use `python3 scripts/demo.py --state state/demo-01` with a new directory to retain both roles' files. Each role writes JSON events to stdout and QuickFIX writes UTC-stamped session and wire logs in that role's directory. Render a wire log with visible delimiters using this command.

```sh
tr '\001' '|' < state/demo-01/initiator/FIX.4.4-OMS-SIM.messages.current.log
```

`METRICS` reports process-lifetime logons, unique execution reports applied, duplicate execution reports and rejects observed. Rejects include session rejects received, rejected executions applied and cancel/business rejects received. A replayed cancel reject can increment this counter again. The initiator's `STATUS <id>` reads its durable projection, even during a disconnect. All accepted IDs in the order chain resolve to its latest state. Counts and sequence numbers in JSON are decimal strings. FIX timestamps use UTC.

## Interpret a failure

- **Command error.** The local parser refused the command or the session was offline. Correct the syntax or wait for `logon` and retry.
- **Session reject (35=3).** Inspect RefSeqNum (45), RefTagID (371), SessionRejectReason (373) and Text (58) in the wire log. Correct the required field or encoding. For a bad checksum or unparseable frame, inspect the QuickFIX event log. The engine may discard the frame before the application callback.
- **Order rejected (35=8, 150=8).** Inspect the execution's reason, then send a corrected order with a fresh ClOrdID. A rejected new order has zero filled shares.
- **Cancel/replace rejected (35=9).** Inspect OrigClOrdID, the reported order status and Text. Look up the current order, then retry with a fresh request ID. Cancel requires the accepted total quantity, including already executed shares.
- **Business reject (35=j).** The simulator reports conflicting reuse of an ID. QuickFIX also uses this message for unsupported message types or missing conditionally required fields. Inspect RefMsgType, BusinessRejectReason and Text.
- **Uncertain send, deferred reply or lost connection.** Restart or reconnect on the same port using the same role directories. QuickFIX requests missing sequences and gap-fills admin traffic. The broker retries its pending outbox at logon. Query the projection and, when needed, resend the identical versioned command with the same ID. The broker replays its saved responses. A fresh ID represents another instruction.
- **Fatal journal error or conflicting execution.** Stop both peers, preserve the entire state root and inspect the last event, wire logs and database. A missing component of an existing store prevents startup. Restore both roles from a consistent offline backup, or start a separate simulation in a new directory. Manual edits to sequence numbers can discard outstanding messages.

Take backups with both peers stopped. Each process locks its own role directory. Keep the QuickFIX body, header index, sequence numbers and creation time together with the SQLite database and any SQLite journal. QuickFIX flushes multiple files separately. Recovery covers process restarts and replay, with disk corruption and host power loss requiring operator reconciliation. Retention and log rotation are manual.

## Scope of the listener

Both CompIDs and IPv4 loopback are fixed. Any local process with access to the port can attempt a session. Run on a trusted host. Application instructions contain synthetic orders only. A future venue adapter would need its own settings, credential store, session identity and certification work.
