# US Agentic Institutional Trading Platform

Northline is an offline US equities simulation terminal. A research ticket runs a 400-session pairs experiment, a portfolio worker sizes whole-share targets, and a reviewer approves the exact order batch. The desk then reserves exposure, schedules children, routes to simulated venues, reconciles fills and attributes execution costs. Twenty sibling projects supply executable components and replay workflows.

## Run the demo

From this project directory, run the following command on macOS or Linux. On Linux, set `CC=clang CXX=clang++` in your environment first.

```sh
make offline
```

This builds the workers, verifies all twenty adapters, executes the scripted demo and starts the terminal at [localhost:8765](http://127.0.0.1:8765). For the primary scenario alone, run `make demo`. The initial toolchain and dependency installation needs internet access. Subsequent simulations use local datasets and executables. No provider account or API key is required.

The native build needs Make, Python 3.9+ with venv, rustup, CMake 3.24+, a C++20 compiler, SQLite development headers and patch. Bootstrap uses Python 3.12 for the pinned research environments and Rust 1.99.0 for the native components. It installs uv locally if necessary. macOS uses Xcode command-line tools. On Linux use Clang and set `CC=clang CXX=clang++` for the native build. Allow several GB of disk for separate scientific environments, build caches and the vendored FIX engine. The terminal serves its assets from FastAPI and requires no Node runtime. Its browser tests use Node 22+ and Playwright.

```sh
make doctor
make bootstrap
make verify
make demo
make up
make down
```

The primary fixture selects ALFA and BRAV. Its separate long-only execution exercise buys 39 and 79 shares across seven fills. The final cash balance is **$92,146.55**. Arrival slippage plus fees totals **$2.67**. Replaying the same postings through the Rust OMS and the TCA sibling reproduces the balances and costs. The pairs backtest includes simulated shorts, while the allocation exercise targets 4% per name. The synthetic holdout return is a research result.

![Recorded desk with held-out equity, reconciled orders and venue quotes](docs/overview.png)

## Operate the terminal

The **Recorded demo** is read-only. Its scripted reviewer belongs to a separate simulation database. Select **Interactive session** to work with a fresh account. Run `make access` in a private terminal for the four local role tokens. Use **Access** to enter the token for each action. The browser keeps the active token in memory.

1. In **Research lab**, run the supplied request with the proposer token. Review the chronological holdout, run manifest, allocation and evidence. Select **Create allocation proposal**. Alternatively, enter a bounded limit order in **Trading terminal**.
2. Review side, size, limits, hash and expiry. Enter the approver token and select **Approve exact proposal**. Enter the operator token and select **Reserve orders**.
3. Open **Order monitor** and select **Execute next slice**. Inspect the child, venue, fill and remaining quantity. For a partial fill, select **Request cancel**, then **Confirm cancel**. Review cash and positions in **Portfolio** and arrival slippage and fees in **Cost analysis**.
4. **Risk controls** shows limits, outstanding reservations and reasons for rejection. **Market replay** steps through the native ITCH output. **Multi-asset lab** shows options, ETF baskets, crypto inventory and read-only probability calibration. **Operations** opens each verified component report and exports the audit journal.

[Recorded browser walkthrough](docs/walkthrough.webm) · [Recovery and API runbook](docs/runbook.md)

## Architecture

FastAPI serves the terminal and dispatches fixture research to isolated workers. Approval binds an exact proposal to a reviewer and policy version. The SQLite order journal records the reservation, the C++ scheduler slices the order, and the Rust router chooses a simulated venue. A separate venue database preserves receipts across restarts. The Rust order management system and the transaction cost analysis engine independently replay the resulting fills. [Architecture and design decisions](docs/architecture.md) · [Integration registry](integrations/registry.yaml) · [Versioned contracts](contracts/v1.json)

## Build, test and measure

```sh
make test                 # flagship, API, research, native-boundary and options tests
make test-safety          # credentials, approval, concurrency, policy, market quality
make test-chaos           # restart, receipt redelivery, cancellation, correction, backup
make demo-resilience      # risk reject, unknown receipt, kill switch, late fill, cancel
make demo-replay          # native book, feed gap, blocked dispatch and recovery
make demo-assets          # four independent multi-asset research replays
make benchmark            # parser, book, risk, routing, storage and concurrent submissions
make report               # .state/report.json
make release-check        # credential-pattern scan and Python license inventory
make scan-image           # scan the built container and write package-level findings
make test-ui              # browser roles and responsive UI; run make verify demo first
```

Run `make demo-reset` to regenerate only the recorded demo. `make down` retains local state. `DESK_STATE` selects a separate data directory. `make up PORT=8766` selects a different HTTP port.

The local Apple M5 measurement reached **241.21 approved parent submissions/second** with one writer. Four and eight competing workers achieved 157.23 and 60.87 respectively. The plan's 1,000 commands/second target remains open. The pure Rust decision p99 was 167 ns on the bounded single-symbol sample. Including process startup and serialization raised p99 to 2.44 ms. The 642-byte book fixture exercises a warm in-memory path and several latency measurements approach the clock resolution. [Machine-readable measurements](benchmarks/local-baseline.json)

## Run with Docker Compose

```sh
docker compose --profile offline build terminal
docker compose --profile offline run --rm terminal .venv/bin/python -m desk.cli verify
docker compose --profile offline run --rm terminal .venv/bin/python -m desk.cli demo
docker compose --profile offline up -d terminal
docker compose --profile offline exec terminal .venv/bin/python -m desk.cli access
docker compose --profile offline down
```

Run the native and container servers on separate ports or stop one first. Compose binds the host port to loopback, uses an internal network and stores the two journals on a named volume. The non-root terminal image contains its built workers. The `paper` profile provides a capability report. External brokerage submission remains disabled pending separate account and entitlement verification.

The packaged Linux release was exercised with external networking disabled. The verification ran all twenty component workflows, the primary demo and all 29 flagship tests. The image scan records the tested image ID, advisory database timestamp and remaining findings. [Container scan summary](docs/image-scan-summary.json)

## Scope and assumptions

The execution demo supports whole-share equity limit orders in one synthetic USD account. The calendar, quotes and liquidity come from bounded fixtures. The options, ETF, crypto and prediction-market examples run as separate research replays. The interactive reviewer uses a local role token. [Operating limits and threat model](docs/limitations.md) · [Adapter verification results](integrations/local-verification.json) · [Implementation plan](plan.md)
