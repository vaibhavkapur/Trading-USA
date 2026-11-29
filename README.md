# Agentic Trading Platform

Install Python 3.12 and uv, then run `uv sync --locked` and `uv run pytest` from this directory. The default research source is a versioned, project-authored synthetic session. MCP discovery and the local allowlist both constrain tool calls.

Optional Alpaca research uses the official v2.4.1 MCP server over stdio. Install with `uv sync --locked --extra alpaca`. The adapter forces the paper endpoint and IEX feed, and calls only quote, account and position tools. Account and position times record retrieval. Quote times come from the provider. Unsupported records are marked invalid.

A proposal records its request ID, full terms, expiry and evidence hashes. Buy and sell instructions use the grammar `Buy 2 shares of AAPL at 100.00`. Review the policy decision before approving its full SHA-256 hash. A request ID is unique within a conversation.

The local paper adapter fills a marketable limit at the fixture bid or ask and cancels an unmarketable limit. SQLite serializes concurrent submissions, approval checks, emergency switches and ledger updates. An unknown acknowledgement can be reconciled by the original proposal hash after a restart.
