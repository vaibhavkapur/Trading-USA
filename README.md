# Nasdaq order book reconstruction

Offline replay of Nasdaq TotalView-ITCH 5.0 in BinaryFILE 1.00 framing. The fixture contains invented symbols and synthetic messages. Run the independent reference from this directory with `python3 scripts/oracle.py fixtures/session.bin`. Check fixture reproducibility with `python3 tests/foundation.py`.

The wire layout follows the [September 2026 ITCH 5.0 specification](https://assets.ctfassets.net/mx0rke14e5yt/5Uz6MGJxbo4wRPou8KveFs/0c3143e52b4e9e586db7d9194c444326/9-14-26_TVITCH_5.0.pdf) and [BinaryFILE 1.00](https://www.nasdaqtrader.com/content/technicalsupport/specifications/dataproducts/binaryfile.pdf).

Build the bounded native decoder and run its endian, length and type checks with `cmake -S . -B build && cmake --build build && ctest --test-dir build --output-on-failure`. The standard-library build works offline.

The native book indexes active references across symbols, tracks both sides by price and retains a FIFO queue per level. Execution with a distinct trade price reduces shares at the resting price. A replacement inherits the side and MPID and joins the tail of its new level. Non-displayed trades, crosses and trade breaks leave displayed quantities intact.

Run `./scripts/demo.sh` for the golden replay and an intentional truncation. The CLI streams provisional TSV rows as it reads. Accept an output only after a successful exit and final checkpoint. For known captures, pass the independent expected file fingerprint via `--expect-hash HEX16`.
