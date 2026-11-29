# Design decisions

## Run the entire slice offline

A typed Python workflow, SQLite journal and static HTML dashboard cover the single-operator use case. Dataclasses define the eight domain contracts and the dataset manifest. Version 1 envelopes cross process and persistence boundaries. The zipapp carries the exact configuration and fixture versions. More operators, remote storage or large datasets would require revisiting this design.

## Ground a constrained hypothesis

The filing and market agents have read-only access to an allowlist of SHA-256-pinned package assets. A filing citation addresses the complete evidence record, including accession, timestamp, source, entitlements, fields and original summary. The hypothesis agent selects the predetermined sales-growth template from structured facts. The brief and retrieved prose are inert text. The worker receives only numerical parameters, a Boolean signal and replay bars. A separate cutoff for evaluation allows forward outcomes to be examined after the hypothesis has been fixed.

## Bound the experiment

Only the trusted bundled strategy can run. Each execution uses an isolated Python interpreter, an empty inherited environment and a temporary working directory. It receives at most 64 KiB of JSON and 252 sessions. CPU and wall limits are two and four seconds. The worker applies a zero file-size limit and denies audited file, network and process operations after startup. Linux also enforces a 128 MiB address-space limit. This arrangement depends on the bundled code being trusted. Supporting user-supplied programs would require a different execution boundary.

## Keep independent decisions and durable evidence

The risk implementation reconstructs the ledger independently of the worker. The performance reviewer separately compares final cash with the opening balance. Either reviewer can veto. Acceptance requires an explicit reviewer and rationale through the human review command. Each stage and its trace share one SQLite transaction. A unique stage constraint prevents double commits. Transcript hashes, source pins, and independent replay allow an operator holding a known head and the matching release to check an export. The local store provides no authenticated identity, external time authority, or write-once hardware guarantee.
