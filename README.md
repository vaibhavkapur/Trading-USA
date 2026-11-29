# Execution management system

Replay the same US-equity parent order with TWAP, historical-profile VWAP and participation-of-volume (POV). The C++20 engine schedules and matches children. The Python CLI validates the inputs, compares strategies and calculates transaction costs. The entire demo runs locally on a fictional tape.

## Run the demo

From this directory, with CMake 3.20+, a C++20 compiler and Python 3.9+ on macOS or Linux, run the following. The demo builds the release executable. It uses the standard libraries and requires no downloads or credentials.

```sh
./scripts/demo.sh
```

The supplied mandate buys 400 shares of SYNX over eight minutes. Each fill pays $0.002/share of adverse impact and $0.001/share in fees. The hard participation cap is 18% of each bucket's observed volume. A zero-volume minute provides no capacity.

```text
Algo   Filled Complete %  Arrival bp   VWAP bp   Impact $   Shortfall $  Status
TWAP      400    100.00      7.0825    0.7299      0.800       28.7300  filled
VWAP      400    100.00      6.7400    0.3876      0.800       27.3600  filled
POV       325     81.25      8.5123    2.1588      0.650       37.3650  deadline
```

The historical profile front-loads VWAP on this rising tape. POV targets 13% of volume observed by each decision. The last bucket can fill earlier children but arrives too late to release another. The 75 unfilled shares contribute $9.375 of closing opportunity cost.

```sh
python3 scripts/replay.py --strategy pov --trace
python3 scripts/replay.py --config config/demo.json --market fixtures/session.json --json
ctest --test-dir build --output-on-failure
./scripts/benchmark.sh
```

The trace includes UTC-stamped submissions, fills, cancel requests, acknowledgements, clock gaps and parent progress. The JSON report includes input SHA-256 hashes, the mandate, provenance, fee and impact ledgers, benchmark prices, signed slippage and the shortfall breakdown. The integration test compares the full result to [the expected report](fixtures/expected_report.json).

## Execution path

```mermaid
flowchart LR
    M[Parent mandate and historical profile] --> S[Strategy scheduler]
    S --> R[Available parent shares]
    R --> C[Pending FIFO children]
    T[UTC replay clock and tape] --> V[Venue and participation checks]
    C --> V
    V --> F[Fills and cancels]
    F --> S
    T --> S
    F --> A[Python cost report]
    T --> A
```

- **TWAP** sets a cumulative target for the next close using elapsed slots and the mandate duration. Urgency advances a configurable fraction of the remaining target.
- **VWAP** uses cumulative weights frozen before arrival. A zero-weight slot adds no new target. A deficit from a previous slot can still be worked.
- **POV** uses cumulative reported volume through the current close. The venue enforces the same bucket-level cap for all three strategies. Scheduling and matching use different observations in time.
- **Parent controls** subtract filled and resting shares before releasing children. A cancel request retains its reservation until the venue fills or acknowledges it. Halts and stale quotes suspend execution. A kill latches until replay ends.

## Cost interpretation

Positive slippage is adverse on either side. Arrival and VWAP slippage compare average fill price to the arrival midpoint and the full-window tape VWAP respectively, in basis points. Quoted slippage excludes fees. Implementation shortfall includes executed price difference, explicit fees and the cost of marking residual shares at the terminal midpoint. Impact is already included in the fill price. An unavailable benchmark is reported as JSON `null`.

## Verification and measured latency

CTest runs two native test executables and the Python regression suite. The suite includes hand-checked schedule targets, fixed-seed conservation and participation checks, cancellation races, adverse controls, TCA arithmetic and a repeatable end-to-end report. GitHub Actions also checks formatting and linting, builds with warnings as errors, runs pytest, the demo and the benchmark. CI-only tools are pinned in [requirements-dev.txt](requirements-dev.txt).

On one Apple M5 MacBook Air (arm64, 10 cores), macOS 26.5.1, Apple Clang 21.0.0 and CMake 4.5.1 Release, median scheduler decision times were **4.62 ns TWAP, 4.13 ns VWAP and 3.12 ns POV**. The loop baseline was 0.27 ns. These are batch averages for a warm, in-process calculation. End-to-end replay includes additional parsing, matching and report generation. See the [benchmark methodology](docs/operations.md#latency-baseline).

## Scope

The fixture, symbol and historical weights are hand-authored. Prices use USD mills and orders use whole shares. The input supplies session boundaries in UTC. There is no exchange calendar service, queue-depth model, auction, feed connection or broker adapter. Modeled spread and impact do not change the tape. Results describe this simulation.

See the [contracts and execution assumptions](docs/design.md) and [operator guide](docs/operations.md) for input fields, event ordering, recovery and measurement details.
