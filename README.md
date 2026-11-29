# Statistical Arbitrage Platform

Offline US equity pairs research on seeded synthetic daily closes. The 340-session tape includes an IPO, a delisting with terminal cash settlement, and a two-for-one split. Prices are USD and stored in integer cents. Rebuild the committed tape with `python3.12 scripts/generate_fixture.py`. From this directory use `uv sync --locked` to install the Python 3.12 environment and `uv run pytest` to check it.
