# Prediction Market Analytics

The replay catalog contains original synthetic temperature, electricity and harbor markets with contract rules, a named settlement source and a fixed USD 1 binary payout. All times carry a UTC offset. Prices and quantities use decimal arithmetic.

From the project directory with Python 3.12 and uv installed, run `uv sync --locked`, then `uv run python -m unittest discover -s tests`.

The optional catalog adapter requests binary market metadata from the Kalshi v2 demo host. It uses a fixed GET route, cursor pagination and bounded 429 backoff. An update older than 24 hours flags stale catalog metadata. Catalog timestamps cannot establish when an executable quote was observed. Offline tests use a mocked HTTP transport.

At one hour before each close the replay selects the freshest observed book already received by that instant. Each forecast includes both side depths, cumulative volume in contracts, the YES spread in USD and complementary midpoint probabilities. Books older than 15 minutes, thinner than 10 contracts per side or wider than USD 0.10 carry liquidity warnings.

Calibration counts each eligible contract once, excludes void, ambiguous and outstanding resolutions, and reports the scored fraction of both the full catalog and determinate settlements. Five fixed probability bins retain empty bins with null statistics. Binary log loss uses natural logarithms and a 1e-15 floor on the probability assigned to the realized outcome.
