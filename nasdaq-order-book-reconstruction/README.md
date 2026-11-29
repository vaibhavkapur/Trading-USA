# Nasdaq order book reconstruction

Replay one complete Nasdaq TotalView-ITCH 5.0 session into a displayed, order-level book. The C++20 CLI reads a local, decompressed BinaryFILE and writes versioned TSV with per-symbol quotes, trade reports and a final verification checkpoint. The included 642-byte capture is entirely synthetic.

## Run the demo

From this directory, with a C++20 compiler, CMake 3.20+, Python 3.8+ and a POSIX shell:

```sh
./scripts/demo.sh
ctest --test-dir build --output-on-failure
```

The demo builds in Release mode, verifies the fixture fingerprint, compares the output with the golden file, then truncates the final ITCH payload. Selected output below uses spaces for readability.

```text
top         6  34200000000685  A  1  ALFA  1000100  100  -        0
top         7  34200000000822  F  1  ALFA  1000100  175  -        0
top         8  34200000000959  A  1  ALFA  1000100  175  1000300  50
checkpoint  22  642  2  1  c2ae04681802beb5  ddce557295903a74
error       1   truncated_payload  22  626
```

Two buy orders at $100.0100 make a 175-share best bid. The next add places 50 shares at $100.0300 on the ask. The checkpoint belongs to the intact file. The error comes from the separate truncated run.

```sh
# Replay an intact file or independently regenerate the reference output.
build/itch-replay fixtures/session.bin --expect-hash c2ae04681802beb5
python3 scripts/oracle.py fixtures/session.bin

# A C++-only build can omit the test interpreter.
cmake -S . -B build-native -DBUILD_TESTING=OFF -DCMAKE_BUILD_TYPE=Release
cmake --build build-native --parallel
```

## Architecture

```text
BinaryFILE → bounded frame reader → typed ITCH decoder → session dispatcher
                                                          ├─ directory by locate
                                                          ├─ active order index
                                                          │   └─ bids/asks → price → FIFO + total shares
                                                          └─ non-displayed trades, crosses and breaks
                                      replay output ← top quotes and final checkpoint
```

- **Displayed orders.** A/F add orders. E/C reduce the resting order even when the execution price differs or the print flag is N. X cancels shares, D removes the remainder and U moves the replacement to the tail of its price level. Side and attribution survive replacement. Updates address the transmitted order ID, including an order behind the head of a queue.
- **Session and tape.** S controls session boundaries. R assigns each symbol its daily locate. P and Q emit separate trade rows, and B emits a match-number break. These rows preserve displayed liquidity. The output omits a consolidated time-and-sales calculation.
- **Units.** Prices are integers in USD 0.0001 units. Individual displayed quantities use 32-bit whole shares and level totals use 64 bits. Timestamps retain nanoseconds from exchange-local midnight. Absolute UTC conversion requires a session date and America/New_York offset external to the file.
- **Storage.** Replay streams the file using a fixed 50-byte payload buffer. Memory scales with active orders, price levels and registered symbols. Closed IDs can be retired. A file hash covers all bytes, including administrative messages and the terminator. A second hash covers final queue order, remaining shares, prices and attribution.

The supported format is pinned to Nasdaq's September 14, 2026 TotalView-ITCH 5.0 PDF and BinaryFILE 1.00. The parser reads fields used for displayed-book reconstruction. The exact administrative skip list, TSV schema, trade-offs and recovery procedure are in the [operator guide](docs/replay.md). [ITCH specification](https://assets.ctfassets.net/mx0rke14e5yt/5Uz6MGJxbo4wRPou8KveFs/0c3143e52b4e9e586db7d9194c444326/9-14-26_TVITCH_5.0.pdf) · [BinaryFILE specification](https://www.nasdaqtrader.com/content/technicalsupport/specifications/dataproducts/binaryfile.pdf)

## Verification and measurements

The Python oracle keeps a flat, insertion-ordered map and recomputes the best quotes by scanning active orders. CTest compares every emitted row and both hashes, tests every strict prefix of the fixture, and checks invalid state transitions, unknown references, oversized reductions, duplicate replacements, queue priority and aggregates above 32 bits. The benchmark script generates a larger deterministic capture and checks its entire replay against the oracle before timing.

```sh
./scripts/benchmark.sh
```

Local baseline from November 29, 2026 on a 10-core Apple M5 MacBook Air with 16 GB RAM, macOS 26.5.1, Apple Clang 21.0.0 and Release flags `-O3 -DNDEBUG`. The seed-7 dataset contains 20,000 generated mutations and three session/directory messages in 644,208 bytes. Five passes process 100,015 messages per stage.

```text
stage    messages/s    p50 ns    p95 ns    p99 ns
decode   27,863,856        41        42       125
book        438,196        83       292       458
```

These are single-threaded, in-memory measurements on a shared machine. Decode measures typed decoding of already framed payloads. Book measures application of predecoded messages to a fresh book each pass. Separate passes time individual calls with a monotonic clock, including timer overhead. Throughput includes scheduling pauses across the full passes. File I/O, snapshot formatting, validation against the oracle and final hashing are outside the timed sections. There is no live transport latency measurement.

## Development

CI checks C++ and Python formatting, Python linting, compiler warnings, the demo, CTest and a libFuzzer smoke run. The default offline build uses CTest and small native test executables with zero third-party dependencies. For style checks install the versions pinned in [the project workflow](../.github/workflows/nasdaq-order-book-reconstruction.yml), then run `./scripts/check-style.sh`. With a Clang toolchain that includes libFuzzer:

```sh
cmake -S . -B build-fuzz -DCMAKE_CXX_COMPILER=clang++ -DITCH_FUZZ=ON -DBUILD_TESTING=OFF
cmake --build build-fuzz --target itch-fuzz --parallel
mkdir -p build-fuzz/corpus
cp fixtures/session.bin build-fuzz/corpus/
build-fuzz/itch-fuzz -seed=7 -runs=10000 -max_len=2048 build-fuzz/corpus
```

## Data and scope

The checked-in fixture is a hand-scripted ALFA/BETA book, starting at 09:30:00 local with 137 ns between messages. Its early system events are compressed for demonstration. It uses no random seed or historical trade date. Regenerate it with `python3 scripts/fixture.py OUTPUT`. Generated stress sessions accept `--events N --seed S` and use Python's deterministic local PRNG. The golden fixture and expected output contain no exchange data or credentials.

The workflow accepts local uncompressed historical sessions. Live MoldUDP64/SoupBinTCP, packet sequencing, retransmission, mid-session bootstrap, gzip decompression and Arrow/Parquet export are outside this implementation. It reconstructs Nasdaq displayed liquidity, including odd lots. A best quote here is venue-local and does not represent consolidated NBBO or available hidden size.
