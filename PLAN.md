# Trading USA implementation plan

The repository contains twenty independent portfolio projects for US capital markets and one flagship that integrates them. Each top-level project folder contains its own `plan.md`. No category nesting is used.

## Project index

| # | Project | Plan |
|---:|---|---|
| 1 | Agentic Trading Platform | [plan.md](agentic-trading-platform/plan.md) |
| 2 | Multi-Broker Trading Engine | [plan.md](multi-broker-trading-engine/plan.md) |
| 3 | Options Strategy Engine | [plan.md](options-strategy-engine/plan.md) |
| 4 | AI Financial Research Agent | [plan.md](ai-financial-research-agent/plan.md) |
| 5 | Earnings Analysis Agent | [plan.md](earnings-analysis-agent/plan.md) |
| 6 | Market Microstructure Analytics | [plan.md](market-microstructure-analytics/plan.md) |
| 7 | Nasdaq Order Book Reconstruction | [plan.md](nasdaq-order-book-reconstruction/plan.md) |
| 8 | Smart Order Routing Engine | [plan.md](smart-order-routing-engine/plan.md) |
| 9 | FIX Protocol Trading Gateway | [plan.md](fix-protocol-trading-gateway/plan.md) |
| 10 | Institutional Order Management System | [plan.md](institutional-order-management-system/plan.md) |
| 11 | Execution Management System | [plan.md](execution-management-system/plan.md) |
| 12 | Pre-Trade Risk Engine | [plan.md](pre-trade-risk-engine/plan.md) |
| 13 | ETF Arbitrage Simulator | [plan.md](etf-arbitrage-simulator/plan.md) |
| 14 | Statistical Arbitrage Platform | [plan.md](statistical-arbitrage-platform/plan.md) |
| 15 | AI Portfolio Manager | [plan.md](ai-portfolio-manager/plan.md) |
| 16 | Quantitative Backtesting Platform | [plan.md](quantitative-backtesting-platform/plan.md) |
| 17 | Prediction Market Analytics | [plan.md](prediction-market-analytics/plan.md) |
| 18 | Crypto Market Making Simulator | [plan.md](crypto-market-making-simulator/plan.md) |
| 19 | Transaction Cost Analysis Engine | [plan.md](transaction-cost-analysis-engine/plan.md) |
| 20 | AI Hedge Fund Research Platform | [plan.md](ai-hedge-fund-research-platform/plan.md) |
| 21 | US Agentic Institutional Trading Platform | [plan.md](us-agentic-institutional-trading-platform/plan.md) |

## Suggested implementation order

This is an optional dependency-aware order, not a schedule: start with order book reconstruction, risk and OMS; then build execution and broker integration, quantitative research, and AI workflows.

[Nasdaq Order Book Reconstruction](nasdaq-order-book-reconstruction/plan.md) → [Pre-Trade Risk Engine](pre-trade-risk-engine/plan.md) → [Institutional Order Management System](institutional-order-management-system/plan.md) → [FIX Protocol Trading Gateway](fix-protocol-trading-gateway/plan.md) → [Multi-Broker Trading Engine](multi-broker-trading-engine/plan.md) → [Execution Management System](execution-management-system/plan.md) → [Transaction Cost Analysis Engine](transaction-cost-analysis-engine/plan.md) → [Smart Order Routing Engine](smart-order-routing-engine/plan.md) → [Market Microstructure Analytics](market-microstructure-analytics/plan.md) → [Quantitative Backtesting Platform](quantitative-backtesting-platform/plan.md) → [Statistical Arbitrage Platform](statistical-arbitrage-platform/plan.md) → [ETF Arbitrage Simulator](etf-arbitrage-simulator/plan.md) → [Options Strategy Engine](options-strategy-engine/plan.md) → [AI Financial Research Agent](ai-financial-research-agent/plan.md) → [Earnings Analysis Agent](earnings-analysis-agent/plan.md) → [Agentic Trading Platform](agentic-trading-platform/plan.md) → [AI Portfolio Manager](ai-portfolio-manager/plan.md) → [Crypto Market Making Simulator](crypto-market-making-simulator/plan.md) → [Prediction Market Analytics](prediction-market-analytics/plan.md) → [AI Hedge Fund Research Platform](ai-hedge-fund-research-platform/plan.md)

## Shared conventions

- Default to local simulation, historical replay, read-only APIs or explicitly approved paper/sandbox accounts. Live credentials, real-money execution and regulatory certification are out of scope.
- Run the core demo without external credentials using small, committed synthetic fixtures. Keep API keys in environment variables or a secret manager; provide `.env.example` with placeholders only.
- Pin dependencies and source/schema versions. Use UTC internally, exchange-local calendars where relevant, explicit units and decimal/fixed-point arithmetic for monetary ledgers and order quantities.
- Record data provenance, entitlements, timestamps, seed and configuration; do not redistribute restricted market data. Verify broker access, residency eligibility, market-data fees and endpoint behavior before enabling external adapters.
- Write concise ADRs for significant trade-offs, structured logs and an operator-facing error/recovery guide. Never claim live trading results or production-grade compliance from this prototype.
