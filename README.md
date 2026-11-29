# AI Portfolio Manager

A local USD paper portfolio built from a versioned synthetic price history, holdings and policy. From this directory, run `uv sync --locked` and `uv run pytest` with Python 3.12. The checked-in policy defines eligible symbols, lot sizes, risk budgets, exposure caps and cash and turnover limits. Prices are USD per share and all timestamps are UTC.

The optimizer uses 36 synthetic daily returns, annualizes sample covariance by 252, shrinks toward its diagonal and adds a small positive ridge. It assumes zero expected excess returns. Equal-weight and risk-budget references are projected into the feasible set. Minimum variance directly minimizes portfolio variance. All three share the same risky sleeve, caps and one-way turnover limit including cash.

The monitor compares current and target weights including cash. It triggers on a threshold crossing or a policy breach. Sell orders precede buys, each position is rounded down to its lot, and fees round up to the cent. The independent gate checks the actual post-cost ledger, caps and turnover. A rounded basket that fails any check is rejected as a whole.

The paper desk persists an immutable proposal hash, UTC approval window and local SQLite audit trail. A named reviewer approves that exact hash. The desk recomputes the basket against current inputs and records the complete fill atomically. Identical retries return the original receipt. The offline explanation renders computed facts. An optional local Ollama model can prioritize those facts through structured output.
