# Crypto Market Making Simulator

An offline BTC/USD market-making simulation. All quotes and fills are local. Run the feed decoder checks with Python 3.9+:

```sh
PYTHONPATH=src python3 -m unittest discover -s tests
```

The authored fixtures use UTC epoch milliseconds, integer USD ticks and 0.001 BTC lots. Regenerate them with `python3 scripts/fixtures.py`. They contain synthetic Coinbase-shaped messages and deterministic price paths.

Optional public capture uses a separate virtual environment with `pip install -r requirements-capture.txt`. Run `PYTHONPATH=src python3 -m mm.capture kraken /tmp/btc.jsonl --seconds 30` after checking your venue access and data permissions. The adapter reconnects on a gap, failed checksum, timeout or disconnect and waits for a fresh snapshot. The offline workflow needs no credentials.

The Rust quote policy uses integer ticks, rounds a half-tick midpoint outwards, and sizes each side against its remaining inventory capacity. Run its invariant tests with `cargo test --offline`.

Build the replay binary with `cargo build --locked --offline` before running the combined Python suite. Conservative FIFO estimates require eligible public print volume to consume displayed size ahead. Requotes wait for cancellation acknowledgment. The ledger uses decimal USD, FIFO cost basis and a configurable simulated maker fee.
