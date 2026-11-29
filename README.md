# AI Portfolio Manager

A local USD paper portfolio built from a versioned synthetic price history, holdings and policy. From this directory, run `uv sync --locked` and `uv run pytest` with Python 3.12. The checked-in policy defines eligible symbols, lot sizes, risk budgets, exposure caps and cash and turnover limits. Prices are USD per share and all timestamps are UTC.
