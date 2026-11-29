# ETF Arbitrage Simulator

A deterministic local study of a synthetic ETF and its two-stock basket. Run commands from this directory with Python 3.9 or later.

```sh
python3 scripts/make_fixture.py
PYTHONPATH=src python3 -m unittest discover -s tests
```

The fixture describes seven independent one-minute episodes with UTC quotes, top-of-book sizes, a cash component and an effective-dated forward split. All prices and cash are USD. Each episode starts with the original basket.
