# Prediction Market Analytics

The replay catalog contains original synthetic temperature, electricity and harbor markets with contract rules, a named settlement source and a fixed USD 1 binary payout. All times carry a UTC offset. Prices and quantities use decimal arithmetic.

From the project directory with Python 3.12 and uv installed, run `uv sync --locked`, then `uv run python -m unittest discover -s tests`.

The optional catalog adapter requests binary market metadata from the Kalshi v2 demo host. It uses a fixed GET route, cursor pagination and bounded 429 backoff. An update older than 24 hours flags stale catalog metadata. Catalog timestamps cannot establish when an executable quote was observed. Offline tests use a mocked HTTP transport.
