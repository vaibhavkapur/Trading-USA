# Crypto Market Making Simulator

An offline BTC/USD market-making simulation. All quotes and fills are local. Run the feed decoder checks with Python 3.9+:

```sh
PYTHONPATH=src python3 -m unittest discover -s tests
```

The authored fixtures use UTC epoch milliseconds, integer USD ticks and 0.001 BTC lots. Regenerate them with `python3 scripts/fixtures.py`. They contain synthetic Coinbase-shaped messages and deterministic price paths.
