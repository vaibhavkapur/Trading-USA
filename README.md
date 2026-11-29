# ETF Arbitrage Simulator

A deterministic local study of a synthetic ETF and its two-stock basket. Run commands from this directory with Python 3.9 or later.

```sh
python3 scripts/make_fixture.py
PYTHONPATH=src python3 -m unittest discover -s tests
```

The fixture describes seven independent one-minute episodes with UTC quotes, top-of-book sizes, a cash component and an effective-dated forward split. All prices and cash are USD. Each episode starts with the original basket.

Per-share indicative bounds equal (cash + sum of constituent shares × bid or ask) / ETF shares per unit. The midpoint is a synthetic intraday estimate. An absent quote, future timestamp, pre-split price, stale quote or excessive cross-symbol skew prevents trading. Age and skew limits are inclusive.
