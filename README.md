# Statistical Arbitrage Platform

Offline US equity pairs research on seeded synthetic daily closes. The 340-session tape includes an IPO, a delisting with terminal cash settlement, and a two-for-one split. Prices are USD and stored in integer cents. Rebuild the committed tape with `python3.12 scripts/generate_fixture.py`. From this directory use `uv sync --locked` to install the Python 3.12 environment and `uv run pytest` to check it.

Pairs are screened on formation-period daily return correlation. We fit levels by OLS and apply a constant-trend Engle–Granger test with one augmentation lag and Bonferroni correction across every pair in the snapshot. The lowest accepted p-value supplies the model. Each rolling z-score uses the preceding 20 spreads.

Signals use the observation close and request a two-leg fill at the following close. Each leg must fit the volume participation limit. Exits retry on later closes. A failed mandatory close invalidates the trial. Borrow accrues over calendar days and the ledger reports gross P&L, fees, slippage, turnover and signed exposure separately.
