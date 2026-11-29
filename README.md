# FIX 4.4 trading gateway

A C++20 OMS initiator submits limit orders to a local exchange simulator over TCP. Both peers persist FIX sequence numbers. The broker journals each decision, and the OMS projects each execution once across duplicate delivery and restarts.

## Build, test and run

From this directory on Linux or macOS, use a C++20 compiler, CMake 3.24+, a build tool such as Make, POSIX patch, SQLite 3 development headers and Python 3.8+. The pinned QuickFIX/C++ source, FIX dictionary and Catch2 tests are bundled. Building and running the demo requires local loopback access and zero external services or credentials.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel 4
ctest --test-dir build --output-on-failure
python3 scripts/demo.py
```

The demo starts two processes on an ephemeral port, submits a 100-share buy, observes a 40-share fill, and restarts both peers. It checks both directions' sequence counters, then retries the original instruction, replaces the quantity and cancels the remainder. Every expected execution is checked against the committed scenario. To retain the databases and wire logs, add `--state state/demo-01` with a new directory.

```text
execution A-FILL    status=1 cum=40 leaves=60 avg=100.00
Both FIX peers resumed their persisted sequence numbers.
status    A-FILL    status=1 cum=40 leaves=60 avg=100.00
duplicate A-ACK     status=0 cum=0 leaves=100 avg=0.00
duplicate A-FILL    status=1 cum=40 leaves=60 avg=100.00
execution B-ACK     status=1 cum=40 leaves=80 avg=100.00
execution C-ACK     status=4 cum=40 leaves=0 avg=100.00
```

## Architecture

```mermaid
flowchart LR
  OMS[Versioned OMS commands] --> T[Canonical translator]
  T --> I[FIX initiator]
  I -->|FIX 4.4 on loopback| A[FIX acceptor]
  A --> M[Quote simulator and journal]
  M -->|Stored execution reports| A
  A -->|ExecutionReport| I
  I --> P[ExecID deduplication and order projection]
  P --> S[STATUS and JSON events]
```

## Interactive session

Start the peers in separate terminals using the same state root and port.

```sh
build/gateway acceptor state/manual 19876
```

```sh
build/gateway initiator state/manual 19876
```

After the initiator prints `logon`, enter these commands. Wait for the corresponding execution events to inspect each transition.

```text
v1 NEW A XYZ BUY 100 100.25
v1 REPLACE B A XYZ BUY 120 99.95
v1 CANCEL C B XYZ BUY 120
STATUS A
METRICS
PING
QUIT
```

NEW takes a fresh ID, symbol, side, total shares and USD limit price. REPLACE adds the current accepted ID after the fresh ID. CANCEL takes a fresh ID, current accepted ID, symbol, side and current total shares. Use whole quantities from 1 through 1,000,000 and positive limits through 999,999.99 with at most two decimals. IDs are case-sensitive ASCII letters, digits, underscores or hyphens, up to 32 characters. Execution statuses are new (0), partial (1), filled (2), canceled (4) and rejected (8). The OMS preserves the stable OrderID across replacements. Enter `QUIT` at the acceptor to stop it.

## Verification and limitations

The test suite covers canonical translation, fixed-point round trips, fill conservation, cancel/replace chains, invalid transitions, execution deduplication, malformed messages and missing store components. A separate wire peer checks resend requests, admin gap fills, original sending times and continued sequence numbers after an unexpected TCP disconnect. The full demo checks live peers against synthetic expected results. The FIX packet fixture uses a fixed UTC timestamp and printable pipes for SOH. The wire test verifies its BodyLength and CheckSum, then refreshes timestamps for the session latency check.

XYZ uses a fixed 99.90 bid and 100.00 ask, with 40 shares of liquidity per marketable instruction. The simulation runs continuously and models neither queue priority nor time-driven fills. It supports one local OMS and one broker. Transport authentication, live execution, regulatory certification and host power-loss durability are outside its scope.

## Measured baseline

On an Apple M5 (10 cores, 16 GB), macOS 26.5.1 arm64, Apple Clang 21 Release build and SQLite 3.51.0, one local run on November 29, 2026 measured **1.011 ms p50, 5.228 ms p95 and 10.929 ms p99**. Run `python3 scripts/benchmark.py` to repeat it. The Python driver times from writing a one-share crossing order to receiving the projected fill event. It submits one order at a time, discards five warm-ups and reports nearest-rank percentiles over 100 orders with both journals enabled. The figures include local scheduling, standard I/O, JSON processing, FIX transport and persistence on this shared machine.

[Design decisions and fixture provenance](docs/decisions.md) · [Operator and recovery guide](docs/operations.md) · [Implementation plan](plan.md)

This product includes software developed by quickfixengine.org (http://www.quickfixengine.org/). The distribution retains the [upstream license](vendor/QuickFIX-LICENSE).
