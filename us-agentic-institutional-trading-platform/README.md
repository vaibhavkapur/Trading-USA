# US Agentic Institutional Trading Platform

Northline is project 21 in [Trading-USA](../README.md). It connects twenty sibling projects to take an equity pair from a 400-session research experiment through portfolio sizing, review of the exact orders, simulated execution and reconciliation in a local web terminal.

> **Simulation scope.** The desk trades synthetic equity fixtures in a USD account. The recorded demo uses a scripted reviewer. In an interactive session, a local approver reviews and signs off on the exact proposal. Brokerage submission is disabled.

## Key Capabilities

- **Research and allocation.** Inspect the dated filing evidence, chronological holdout and whole-share targets behind a proposal.
- **Approval and execution.** Bind approval to the proposal hash, reserve exposure, schedule child orders and route them to simulated venues.
- **Accounting and recovery.** Reconcile fills, fees, cash and positions against the venue journal. Compare the results with independent order-management and transaction-cost engines.
- **Market replay.** Step through Nasdaq ITCH order-book updates and inspect separate options, ETF, crypto and prediction-market fixtures.

## Architecture

FastAPI serves the terminal and dispatches fixture research to isolated workers. Approval binds an exact proposal to a reviewer and policy version. The SQLite order journal records the reservation, the C++ scheduler slices the order, and the Rust router chooses a simulated venue. A separate venue database preserves receipts across restarts. The Rust order management system and the transaction cost analysis engine independently replay the resulting fills. [Architecture and design decisions](docs/architecture.md) · [Integration registry](integrations/registry.yaml) · [Versioned contracts](contracts/v1.json)

## Project Layout

- [desk/](desk/) contains the API, research orchestration, order journal, execution logic and CLI.
- [frontend/](frontend/) contains the web terminal and browser checks.
- [integrations/](integrations/) and [contracts/](contracts/) define sibling adapters, expected results and shared schemas.
- [config/](config/) holds the venue, calendar and risk fixtures.
- [tests/](tests/) exercises the desk. [benchmarks/](benchmarks/) holds the recorded measurements.

## Quick Start (Offline, No Secrets or Accounts)

Run the commands from this project directory on macOS or Linux. The first build downloads dependencies. Subsequent simulations use local workers and data.

The native build needs Make, Python 3.9+ with venv, rustup, CMake 3.24+, a C++20 compiler, SQLite development headers and patch. Bootstrap uses Python 3.12 for the pinned research environments and Rust 1.99.0 for the native components. It installs uv locally if necessary. macOS uses Xcode command-line tools. On Linux use Clang and set `CC=clang CXX=clang++` for the native build. Allow several GB of disk for separate scientific environments, build caches and the vendored FIX engine. The terminal serves its assets from FastAPI and requires no Node runtime. Its browser tests use Node 22+ and Playwright.

### 1. Run the Offline Demo (One Command)

```bash
make offline
```

This builds the workers, verifies all twenty integrations, runs the recorded demo and starts the terminal. To replay the primary scenario after setup, use `make demo`.

### 2. Run Automated Tests (One Command)

```bash
make test
```

This runs the flagship API, research, execution and recovery suites, followed by the options-engine test.

### 3. Run the Web Terminal

```bash
make up
```

Open the [local terminal](http://127.0.0.1:8765). Use `make down` to stop the server.

The **Recorded demo** is read-only. Its scripted reviewer belongs to a separate simulation database. Select **Interactive session** to work with a fresh account. Run `make access` in a private terminal for the four local role tokens. Use **Access** to enter the token for each action. The browser keeps the active token in memory.

1. In **Research lab**, run the supplied request with the proposer token. Review the chronological holdout, run manifest, allocation and evidence. Select **Create allocation proposal**. Alternatively, enter a bounded limit order in **Trading terminal**.
2. Review side, size, limits, hash and expiry. Enter the approver token and select **Approve exact proposal**. Enter the operator token and select **Reserve orders**.
3. Open **Order monitor** and select **Execute next slice**. Inspect the child, venue, fill and remaining quantity. For a partial fill, select **Request cancel**, then **Confirm cancel**. Review cash and positions in **Portfolio** and arrival slippage and fees in **Cost analysis**.
4. **Risk controls** shows limits, outstanding reservations and reasons for rejection. **Market replay** steps through the native ITCH output. **Multi-asset lab** shows options, ETF baskets, crypto inventory and read-only probability calibration. **Operations** opens each verified component report and exports the audit journal.

### 4. Other Commands

```sh
make test                 # flagship, API, research, native-boundary and options tests
make test-safety          # credentials, approval, concurrency, policy, market quality
make test-chaos           # restart, receipt redelivery, cancellation, correction, backup
make demo-replay          # native book, feed gap, blocked dispatch and recovery
make demo-assets          # four independent multi-asset research replays
make benchmark            # parser, book, risk, routing, storage and concurrent submissions
make report               # .state/report.json
make release-check        # credential-pattern scan and Python license inventory
make scan-image           # scan the built container and write package-level findings
make test-ui              # browser roles and responsive UI; run make verify demo first
```

Run `make demo-reset` to regenerate only the recorded demo. `make down` retains local state. `DESK_STATE` selects a separate data directory. `make up PORT=8766` selects a different HTTP port.

**Docker Compose.** Use these commands for the container deployment.

```sh
docker compose --profile offline build terminal
docker compose --profile offline run --rm terminal .venv/bin/python -m desk.cli verify
docker compose --profile offline run --rm terminal .venv/bin/python -m desk.cli demo
docker compose --profile offline up -d terminal
docker compose --profile offline exec terminal .venv/bin/python -m desk.cli access
docker compose --profile offline down
```

Run the native and container servers on separate ports or stop one first. Compose binds the host port to loopback, uses an internal network and stores the two journals on a named volume. The non-root terminal image contains its built workers. The `paper` profile provides a capability report. External brokerage submission remains disabled pending separate account and entitlement verification.

## Example Output (Measured Local Run)

The primary fixture selects ALFA and BRAV. Its separate long-only execution exercise buys 39 and 79 shares across seven fills. The final cash balance is **$92,146.55**. Arrival slippage plus fees totals **$2.67**. Replaying the same postings through the Rust OMS and the TCA sibling reproduces the balances and costs. The pairs backtest includes simulated shorts, while the allocation exercise targets 4% per name. The synthetic holdout return is a research result.

![Recorded desk with held-out equity, reconciled orders and venue quotes](docs/overview.png)

### Measured Verification Results

The packaged Linux release was exercised with external networking disabled. The verification ran all twenty component workflows, the primary demo and all 29 flagship tests. The image scan records the tested image ID, advisory database timestamp and remaining findings. [Container scan summary](docs/image-scan-summary.json)

The local Apple M5 measurement reached **241.21 approved parent submissions/second** with one writer. Four and eight competing workers achieved 157.23 and 60.87 respectively. The plan's 1,000 commands/second target remains open. The pure Rust decision p99 was 167 ns on the bounded single-symbol sample. Including process startup and serialization raised p99 to 2.44 ms. The 642-byte book fixture exercises a warm in-memory path and several latency measurements approach the clock resolution. [Machine-readable measurements](benchmarks/local-baseline.json)

## Documented Failure & Recovery Scenario

```bash
make demo-resilience
```

The fixture first rejects a 501-share ALFA order before dispatch. It then submits a valid 15-share order and drops the connection after dispatch. The desk records the order as `UNKNOWN` and places reconciliation on hold. After restart, the operator activates the kill switch, recovers the venue receipt twice and confirms cancellation of the remainder. The final ledger contains one five-share fill and matches the venue. [Recovery scenario](desk/scenarios.py) · [Operator runbook](docs/runbook.md)

## Limitations

The execution demo supports whole-share equity limit orders in one synthetic USD account. Its calendar, quotes and liquidity come from bounded fixtures. Options, ETF, crypto and prediction-market research use separate replays. The interactive roles assume a trusted local operator. The measured submission rate remains below the proposed 1,000 orders per second. [Operating limits and threat model](docs/limitations.md)

## Documentation

- [Architecture and design decisions](docs/architecture.md)
- [Integration registry](integrations/registry.yaml) and [adapter verification results](integrations/local-verification.json)
- [Operator runbook](docs/runbook.md) and [recorded browser walkthrough](docs/walkthrough.webm)
- [Implementation plan](plan.md)
