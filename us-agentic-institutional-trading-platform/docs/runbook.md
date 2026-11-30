# Operator runbook

## Access and state

The terminal listens on 127.0.0.1:8765. Local synthetic account data is readable on loopback. Writes require a server-issued bearer token for the correct role and an `Idempotency-Key`. Reuse the same key and JSON body after a transport timeout. A changed body under the same key is rejected. Role tokens are generated with owner-only permissions in `.state/roles.json`. Use `make access` locally. Never put the token file in a report.

The FastAPI explorer is at `/docs`. Endpoint paths below use the `/api/v1` prefix. Structured failures return an error code, message and request correlation ID.

- Submit `POST /research/tickets` or `POST /backtests` with the supported fixture prompt. Poll `GET /backtests/{ticket_id}` for the manifest, results or failure. Startup resumes outstanding research tickets. The artifact named for the manifest output hash is retained under the account's `artifacts` directory.
- Submit `POST /proposals` with the exact order list and optional source run. Quantities are integer shares and limits are integer USD cents. A linked replacement uses `replaces` with the original canceled parent ID. The approver sends the reviewed hash to `POST /proposals/{id}/approve`. The operator submits `approval_id` and `proposal_hash` to `POST /orders`.
- `POST /orders/{id}/prepare` records a child dispatch intent. `POST /orders/{id}/deliver` performs the final check and consumes a venue receipt. Use the operator-only fixture field `fault` with `disconnect` or `reject` to exercise failure paths. Read the order, risk decision and TCA via their corresponding GET routes.
- `GET /events/stream` streams committed events. `GET /audit?correlation=ID` returns the entire linked research-to-order trace. Add `view=demo` to read the scripted account. `GET /state` includes valuation, reservations, reconciliation and TCA.
- `POST /risk/kill-switch` with a Boolean `enabled` blocks new dispatch and requests cancellations. Inspect pending orders and settle receipts before confirming cancellation. Reset is an operator action and preserves the audit trail. Policy revisions use `POST /risk/policy` with `expected_version` and a bounded `limits` object. Existing approvals and outstanding parents must satisfy the new policy gate.

## Recovery

For `UNKNOWN`, query by the stable child ID using `POST /orders/{id}/recover`. Reconciliation compares venue receipts, unique ledger postings, cash, shares and fees. Resolve the receipt before progressing conflicting orders. For `CANCEL_PENDING`, use `confirm_cancel` after checking for already received fills. A terminal fill price/fee revision uses `POST /orders/{id}/correct` with `fill_id`, the canonical previous fill's `expected_hash`, revised `price_cents` and `fee_cents`. A failed delivery between journals is recoverable with the same recovery command.

For `STALE_QUOTE`, inspect age and sequence. Use **Restore fixture quotes** for a trusted simulation checkpoint. Missing or regressed sequences fail closed. For `APPROVAL_EXPIRED` or `POLICY_CHANGED`, create and review a new proposal. For `COMPONENT_UNAVAILABLE`, run `make doctor` and `make bootstrap`, then retry using the original idempotency key. For `JOURNAL_DIVERGENCE`, stop the server and restore a verified backup into a new state directory.

```sh
.venv/bin/python -m desk.cli backup /tmp/northline-snapshot
mkdir -p /tmp/northline-restored
cp -R /tmp/northline-snapshot /tmp/northline-restored/session
DESK_STATE=/tmp/northline-restored make up PORT=8766
```

Choose fresh paths for each backup or restore. The backup takes the account lock, snapshots both databases, copies research artifacts and reopens the result to verify replay and reconciliation. Inspect any reported hold before resuming dispatch. The backup excludes operator tokens. Restored sessions generate new ones. The reset command only rebuilds the scripted demo account.

## Independent integrations

Run `.venv/bin/python -m desk.cli verify PROJECT_DIRECTORY` for one project or `make verify` for all twenty. Each registry entry gives the capability, worker command, output field, build procedure and reproducible smoke invocation. The source project's own README describes its independent test suite. A nonzero exit, unexpected response or golden mismatch records a failed check. FIX uses two local TCP sockets. No exchange connection is required. Results are under `.state/components` and `.state/checks`.

## Image inventory

After building the offline image, run `make scan-image`. The pinned Grype container reads the exported image locally and downloads its public advisory database. It writes package-level matches to `.state/image-scan.json` and counts to `.state/image-scan-summary.json`. Findings can repeat across packages and environments. Review the severity, affected version, fix state and reachability in the intended deployment. The manual CI release job retains the full report. The [local scan summary](image-scan-summary.json) identifies the tested image and advisory database.
