# Operator recovery

Select the same database and conversation used for the original request. Read the trace with `paper-desk history CONVERSATION`. Read global execution-switch events with `paper-desk history _operator`.

- **Stale, future-dated, missing or invalid evidence.** Inspect the cited tool, source and UTC time. A draft requires four fresh replay observations. For a fresh replay session, select a new database with `--db .state/session2.sqlite`. The original account and audit trail remain available. For external reads, inspect the paper credentials, feed access and adapter version.
- **Unsupported request or symbol.** Use the documented grammar and a configured fixture ticker. Research tool output is data and cannot supply order instructions.
- **Policy rejection.** Inspect the reasons and exposure in the proposal. A rejected order can be revised by making a new proposal with a new request ID. Concurrent fills can change holdings or cash between approval and submission.
- **Approval missing or expired.** Review the exact stored terms and digest. Approve again while the proposal is current. Once its three-minute expiry passes, create a fresh proposal. The approval window is at most one minute.
- **Unknown or modified proposal.** Verify the database, conversation and full hash. For a modified database record, preserve the file for investigation. Start a new session from the original fixture.
- **Request ID conflict.** Retry identical input with the original ID. Assign a new ID to a changed instruction.
- **Timeout or lost response.** Run `paper-desk reconcile CONVERSATION PROPOSAL_HASH`. A known receipt returns filled or cancelled. For `order_not_found`, retry the original submission with its original hash and a current approval. A repeated submission for an existing receipt cannot create another fill.
- **Execution disabled.** Inspect the switch event. Reconciliation works while disabled. The operator can explicitly resume with `paper-desk switch enable`.
- **Nonmarketable limit.** The local adapter records a terminal cancellation with zero filled shares. Review a new proposal if the intended terms change.

Dates and times are UTC. The paper ledger uses USD and whole shares. The fixture and policy files ship in the wheel. The repository excludes local databases, caches and environment secrets. External read results can include private cash balances and holdings, so use a private database directory.
