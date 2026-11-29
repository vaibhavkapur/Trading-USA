# Operating the offline replay

## Build and inspect

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel
ctest --test-dir build --output-on-failure
python3 scripts/replay.py --strategy vwap --trace
```

Use `--json` to retain the report and `--trace` to include every child event. Both write JSON to stdout. Native build messages from the demo wrapper go to stderr. The parent ID and strategy identify the run, and child IDs are unique within it. The market and config hashes identify the exact input bytes. Replaying identical bytes regenerates the same report. A process runs entirely in memory. To recover, restart from the beginning of the tape.

## Diagnose a run

- **Input rejected.** The replay CLI exits with status 2 and a JSON error on stderr. It emits a report only after all selected strategies succeed. Check the schema version, field types, symbol, profile vintage and UTC grid. Restore the original input when a published digest differs. A missing arrival or terminal observation invalidates the run.
- **Partial completion.** Inspect `progress.due`, `behind`, `pending` and `available` at each close. Compare each bucket's floored capacity with the eligible child quantities and its impacted quote with the parent limit. A cap can round to zero even when the tape has trades. A deadline or early session close cancels every remaining child. Unfilled shares remain visible in the report.
- **Stale or halted.** Look for the suspension status and cancellation reason at the affected timestamp. Check the age, halt flag and bucket volume. Fresh data resumes releases. For missing intervals, `clock_gap` marks the boundary where old orders were pulled. Inspect or repair the source before relying on a partial tape.
- **Kill.** A true kill flag immediately cancels outstanding orders. Clearing the flag on later rows leaves that replay killed. To evaluate a different scenario, change the input and replay under its new hash.
- **Fill after cancel request.** Follow the child ID. One more bucket can match before its acknowledgement. The acknowledged shares are the unfilled balance. A fully filled child leaves no balance to acknowledge.
- **Unavailable metric.** Inspect the benchmark fields, `missing_buckets` and terminal quote age. The JSON report represents unavailable values as null and the console displays n/a.
- **Build or executable missing.** Run the demo script to configure and compile the native core. A custom build can be selected with `--core /path/to/ems_core`. The native test binary used by the Python integration suite can be selected with `EMS_TEST_CORE`.

## Latency baseline

Run `./scripts/benchmark.sh` for the C++20 release build. The benchmark in [benchmark.cpp](../src/benchmark.cpp) constructs a deterministic 390-slot workload for a 100,000-share mandate. With zero-based slot index `i`, each bucket prints `1000 + (37 * i) % 4000` shares and its historical weight is `1 + (17 * i) % 50`. The decision reads cumulative volume before that slot. No random seed or external dataset is involved.

The harness warms five batches and times 101 more with a monotonic clock. Each batch performs 128 passes over all 390 slots (49,920 decisions). The measured operation is the call that returns the cumulative schedule target. Input generation and profile prefix sums happen before timing. A printed checksum consumes each result. A separate loop traverses the inputs and sums slot numbers. Its timing is reported independently. Percentiles summarize batch mean nanoseconds per decision.

One run on an Apple M5 MacBook Air (10-core CPU, arm64), macOS 26.5.1, Apple Clang 21.0.0, CMake 4.5.1, Release, produced the following output.

```text
case p50_ns_per_decision p95_ns_per_decision checksum
loop 0.27 0.27 1029200640
twap 4.62 5.68 265251822080
vwap 4.13 4.65 263201534464
pov 3.12 4.15 286516500736
```

Scheduling, CPU frequency and compiler optimization affect the result. These figures concern the target calculation on this synthetic input. Venue matching, Python orchestration, file I/O and reporting are outside the measured region.
