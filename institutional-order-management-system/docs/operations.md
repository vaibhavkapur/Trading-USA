# Operator guide

Run commands from the repository root. In the examples, `oms` stands for `target/debug/institutional-oms`. CLI access trusts the OS user who owns the database. Protect that file and its WAL/SHM siblings with ordinary directory permissions. The HTTP listener binds to IPv4 loopback and requires local tokens.

## Lost responses and stale versions

Retry the identical request with the same client key after a timeout. The service returns the original event receipt. For HTTP 409, read the projected order and compare its version with the command. If lag is present, let the worker drain. If the business action still applies, send a revised command with a fresh key and the current version. Investigate a conflicting execution ID against its original report.

HTTP 401 indicates missing or invalid credentials. HTTP 403 indicates a role mismatch. Invalid domain inputs return 422. Missing projected orders return 404. HTTP 500 emits a structured service log. CLI failures write JSON to stderr and return status 1. A completed CLI reconciliation with differences writes the breaks to stdout and returns 2.

## Unknown gateway decision

Read the order's pending operation and request version. In this simulator, supply the confirmed mock broker decision using the broker role. For example, after a version-1 submit and a version-2 unknown report, issue the following command.

```json
{"schema_version":1,"client_key":"resolve-1","order_id":"DEMO-1","expected_version":2,"command":{"kind":"resolve","request_version":1,"outcome":"accept"}}
```

Restarting the service leaves the uncertainty visible. A pending submit must be confirmed before a fill can be booked. A fill following a terminal cancellation is rejected and requires investigation against the mock statement. The prototype has no correction or bust workflow.

## Worker recovery

Restart `oms local.sqlite serve` using the same file and tokens, or run `oms local.sqlite worker` once. The worker resumes from its persisted offset. `oms local.sqlite metrics` reports the outbox backlog, total stream records, unique applied events, latest acknowledgement, pending deliveries and unknown orders. When drained, both backlog values are zero and applied events equal journal events. Duplicate publications can make stream records exceed unique events.

The standalone worker accepts `--crash-after-publish` and `--crash-after-apply`. Each exits with status 75 at the selected durable boundary on the next available record. Use a temporary demo database for these experiments.

If the worker logs an out-of-order event or a schema error, preserve the database for inspection. A checkpoint stays at the last acknowledged delivery. Verify the database version, journal and stream ordering, and use a consistent backup if the stream or journal has been damaged. Rebuilding the order and position tables repairs projections only. For a local backup, stop all writers and use SQLite's backup facility or copy the database and its associated WAL files together.

## Projection or reconciliation discrepancy

1. Drain pending work and compare `state` with `replay` at the same cutoff.
2. If projections differ, run `rebuild --full`, compare again, then take a new `snapshot`. If rebuilding is interrupted SQLite rolls back the replacement.
3. For a statement mismatch, inspect the field, ledger value and broker value. A JSON null marks a missing row. Verify the cutoff, side, execution identities and fee units against the fixture. Retain the break until the discrepancy is understood.

The service writes a structured error and retries after one second when worker processing fails. A persistent failure leaves lag visible. Direct SQL edits to the journal, inbox or checkpoints invalidate the delivery guarantees.
