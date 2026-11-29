# FIX 4.4 trading gateway
Build from this directory with a C++20 compiler, CMake 3.24+, SQLite 3 development headers, patch and Python 3.8+. Linux and macOS are supported.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build -j 4
ctest --test-dir build --output-on-failure
```

Run `build/gateway acceptor state 19876` and `build/gateway initiator state 19876` in separate terminals. Both use IPv4 loopback. Enter `PING` at the initiator for a FIX TestRequest/Heartbeat exchange. Enter `QUIT` for a clean logout. Use the same state directory on restart to resume the session. QuickFIX wire logs, events and sequence stores are in the per-role subdirectories.

This product includes software developed by quickfixengine.org (http://www.quickfixengine.org/).

The versioned OMS contract supports whole shares (1–1,000,000) and positive USD limit prices with up to two decimal places. Client IDs are case-sensitive ASCII letters, digits, underscores or hyphens, up to 32 characters. Each cancel or replace refers to the most recently accepted ClOrdID.

Run `python3 scripts/demo.py` after building. It places a crossing order, observes a partial fill, restarts both processes, replays the order, replaces its total quantity and cancels the remainder. The committed fixture checks each expected result. Use `STATUS A` to inspect the latest projection by any accepted ID in a chain. Use `METRICS` for process-local counters.

The independent wire-peer test checks retransmitted sequence numbers, PossDupFlag, OrigSendingTime, incoming and outgoing gap fills, and separate session and order rejection messages. Session state belongs to a single process per role. Restart both peers using their existing directories. Preserve both FIX and SQLite files when moving state.
