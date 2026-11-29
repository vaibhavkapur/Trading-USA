# Architecture decisions

## Delegate FIX sessions to QuickFIX/C++

The committed release archive supplies QuickFIX/C++ 1.16.0, its FIX 4.4 dictionary and its bundled Catch2 3.4.0 amalgamation. CMake verifies the archive SHA-256 before extraction. Dependencies for the core build come from the checkout and the host toolchain. [Upstream release](https://github.com/quickfix/quickfix/releases/tag/v1.16.0) · [QuickFIX documentation](https://quickfixengine.org/c/documentation/) · [FIX 4.4](https://fixtrading.org/standards/fix-4-4/)

The engine's IPv4 acceptor in this release binds to all interfaces. The checked-in patch binds it to loopback. A second change passes the nonstop-session flag into the session constructor before it checks the store creation time. This preserves sequence state across UTC date changes. The session regression test restarts from an older creation timestamp. Recheck both changes when updating the pinned release.

## Use one SQLite journal per peer alongside the FIX file store

The venue commits request identity, immutable reply payloads, the latest order snapshot and pending delivery in one transaction. It hands each reply to the FIX session before clearing the pending flag. A crash in between can cause repeat delivery. Stable ExecIDs allow the OMS to atomically record each execution and advance its projection once. A conflicting ExecID or impossible transition stops the OMS for investigation. SQLite uses schema version 1, full synchronization and the host SQLite 3 library. Store and projection ownership is exclusive per role.

The wire protocol handles missing sequence numbers. Application replay handles repeated instructions at fresh sequence numbers. The request fingerprint includes MsgType and the FIX body except TransactTime. The canonical translator normalizes prices. The raw FIX peer must retain the same field values and representations on retry.

## Use a deterministic quote for matching

The only instrument is the synthetic symbol XYZ denominated in USD. An accepted buy limit at or above 100.00 executes against the ask. An accepted sell limit at or below 99.90 executes against the bid. Each new or replace instruction has up to 40 shares available. Unfilled shares stay open until a replace or cancel. Because every trade on one side uses a single price, its cumulative average equals that price. All quantities and prices use integers internally. Quote replenishment per instruction makes the fixture reproducible. The model omits queues, market data, exchange calendars, market orders and background fills.

The simulator supports one trusted OMS and one venue, continuous sessions, and same-side, same-symbol quantity and price replacements. It retains request and execution IDs for the lifetime of the state directory. For portfolio-scale local demonstrations, two native processes keep packet logs and cold restarts directly observable.
