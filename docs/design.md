# Design decisions

## Use deterministic intent and typed evidence

A small full-match grammar translates research and order requests. The read registry intersects discovery with a static allowlist. Replay implements the MCP list and call operations in process. External research uses the MCP SDK and the official server over stdio. Numeric projections and an event vocabulary constrain tool output. The research path has no operator commands or execution tools. Free-form model reasoning can be added behind the same proposal boundary.

## Store the local workflow in SQLite

One database holds a synthetic account, approvals, terminal simulator receipts and ordered trace events. The user version identifies the database schema. Serialized messages carry version 1. A write transaction serializes each operator action. Refusals roll back partial work to a savepoint and commit the request and reason. A second process sees the same fills and switch state. SQLite keeps the demo runnable without an external service. Database-file access is the trust boundary.

## Bind intent before execution

Canonical sorted JSON includes every proposal term, the conversation, request ID, evidence digests and expiry. SHA-256 of that JSON identifies the reviewed proposal and the client order. Reusing an ID with changed wording produces a conflict. Each successful submission consumes that identity by writing one primary-keyed receipt. The account starts from the fixture cash and holdings and applies signed fills using decimal USD. For buys, policy values the resulting position at the greater of the limit and current ask. Sells must be covered by settled simulator holdings.

## Isolate broker reads and simulator state

The optional child server sees paper keys and exposes the toolsets required for reads. The client permits only three specific read operations within those toolsets. It uses the SDK's restricted child environment and supplies the official data URL. Unknown account properties and free text never enter an order. External observations use the real UTC clock. Replay decisions use their own persisted clock anchor. No broker order endpoint is part of the application.

## Represent ambiguous acknowledgements explicitly

The simulator stores the authoritative terminal receipt and its acknowledgement flag atomically. A lost reply can leave the caller with an unknown status and unknown filled quantity. Status lookup finds the same receipt after a restart. Reconciliation records the result without matching again. This exercises ambiguous outcomes locally. An external broker adapter would need its own durable send intent and recovery protocol.
