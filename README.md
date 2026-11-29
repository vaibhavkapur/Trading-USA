# Execution management system

An offline US-equity execution simulator. Build the C++20 core with CMake and a C++20 compiler.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build
ctest --test-dir build --output-on-failure
```

Time advances on replay events. Quantities are integer shares. Prices and per-share costs are in thousandths of a US dollar (mills). Market orders cross the spread and pay fixed adverse impact. Limit orders can execute only at a modeled price within the parent limit. The venue shares one rounded-down participation allowance among children in each bucket.

TWAP uses the cumulative equal-time target for the next bucket. An urgency of 0 uses the base curve. An urgency of 10,000 basis points releases the full order immediately. The scheduler subtracts filled and pending shares before releasing a child. A child reaching its configured age becomes eligible for cancellation.

VWAP follows a frozen historical profile with one nonnegative weight per slot. POV targets its configured fraction of cumulative observed tape volume, starting at zero. New children first become eligible in the following bucket. Both strategies retain the same per-bucket execution cap as TWAP.

Run `./scripts/demo.sh` to build and compare all three strategies. Use `--strategy pov --trace` for the versioned event ledger with UTC timestamps, cancel requests, acknowledgements, fills, reserved shares and schedule deficits. Use `--market PATH --config PATH` to supply matching version-1 inputs. A halt or stale quote cancels resting orders and suspends release until a fresh tradable snapshot arrives. A kill flag latches for the remainder of the replay.
