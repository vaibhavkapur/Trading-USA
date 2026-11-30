# Trading USA

Twenty standalone projects cover US equity research, market data, portfolio risk and order execution. Their offline demos use filing evidence, synthetic prices and simulated venues. Each project runs from its own directory. Project 21, the [US Agentic Institutional Trading Platform](us-agentic-institutional-trading-platform/), connects all twenty through an approval-gated trading workflow with a local web terminal.

## Getting started

Start with the AI Hedge Fund Research Platform. Its offline demo uses Python 3.9 or later on macOS or Linux with SQLite and an IANA time zone database. It uses the Python standard library and requires no API keys.

```bash
git clone https://github.com/vaibhavkapur/Trading-USA.git
cd Trading-USA/ai-hedge-fund-research-platform
python3 desk.py demo
python3 -m unittest discover -s tests -v
```

Open `.research/dashboard.html` to inspect two allocations based on the same Apple filing and synthetic price series. On $10,000 of simulated capital, the 25% allocation earns $150.99 after fees and proceeds to human review. The 75% allocation earns $465.56, but its peak concentration of 75.96% exceeds the 40% risk limit. [Demo inputs](ai-hedge-fund-research-platform/src/research/assets/) · [Expected results](ai-hedge-fund-research-platform/fixtures/expected_demo.json)

## Projects

### Flagship integration

- [US Agentic Institutional Trading Platform](us-agentic-institutional-trading-platform/) — Takes a cited research proposal through portfolio sizing, approval of the exact orders, risk reservation, simulated fills, USD accounting and transaction cost analysis.

```bash
cd Trading-USA/us-agentic-institutional-trading-platform
make offline
make test
```

The first run installs locked dependencies and builds the Python, Rust and C++ workers. On Linux, export `CC=clang CXX=clang++` before building. Verification exercises all twenty sibling projects on local fixtures, including separate subsystem replays. The [integration registry](us-agentic-institutional-trading-platform/integrations/registry.yaml) identifies each workflow and the [verification results](us-agentic-institutional-trading-platform/integrations/local-verification.json) record its outcome.

### Brokerage and execution

- [Multi-Broker Trading Engine](multi-broker-trading-engine/) — Routes equity and ETF orders across three simulated brokers and reconciles fills with cash and positions.
- [Institutional Order Management System](institutional-order-management-system/) — Journals orders, fills, and cancellations and reconstructs the book after a restart.
- [Pre-Trade Risk Engine](pre-trade-risk-engine/) — Checks equity limit orders against account policy, reserves exposure on approval, and releases it as executions arrive.
- [Smart Order Routing Engine](smart-order-routing-engine/) — Compares three routing policies on the same order and venue quotes, accounting for fees and outstanding shares.
- [Execution Management System](execution-management-system/) — Runs TWAP, VWAP, and participation-of-volume schedules against the same synthetic equity tape.
- [FIX Protocol Trading Gateway](fix-protocol-trading-gateway/) — Connects a local OMS and simulated exchange over FIX 4.4 and recovers session state across restarts.

### Market data and execution analytics

- [Nasdaq Order Book Reconstruction](nasdaq-order-book-reconstruction/) — Rebuilds a displayed order book from Nasdaq TotalView-ITCH 5.0 messages and exports quotes, trades, and a verification checkpoint.
- [Market Microstructure Analytics](market-microstructure-analytics/) — Replays equity events across two venues to measure spreads, depth, and post-trade price changes.
- [Transaction Cost Analysis Engine](transaction-cost-analysis-engine/) — Compares execution schedules using fills and quotes, including rebates, partial fills, and stale market data.

### Quantitative research and simulation

- [Quantitative Backtesting Platform](quantitative-backtesting-platform/) — Runs three equity strategies against a cost-matched benchmark and reproduces their results from archived inputs.
- [Statistical Arbitrage Platform](statistical-arbitrage-platform/) — Selects a pair using historical formation data and compares two entry rules over a 400-session synthetic dataset.
- [ETF Arbitrage Simulator](etf-arbitrage-simulator/) — Replays seven ETF price dislocations to show how fees and incomplete hedges change the outcome of a basket trade.
- [Options Strategy Engine](options-strategy-engine/) — Prices a synthetic call vertical, computes Greeks and evaluates expiration payoffs with partial leg fills.
- [Crypto Market Making Simulator](crypto-market-making-simulator/) — Compares fixed-spread and inventory-skewed quotes on identical BTC/USD events, tracking queue position, fees, and inventory.
- [Prediction Market Analytics](prediction-market-analytics/) — Compares quote-implied probabilities with settled binary outcomes and reports the liquidity available at the forecast horizon.

### Research and portfolio agents

- [AI Financial Research Agent](ai-financial-research-agent/) — Builds dated company briefs with citations to SEC filing passages and XBRL facts.
- [Earnings Analysis Agent](earnings-analysis-agent/) — Replays two quarterly releases and traces each reported change to evidence available at publication.
- [Agentic Trading Platform](agentic-trading-platform/) — Turns equity research into a cited paper order proposal and records approval before simulated submission.
- [AI Portfolio Manager](ai-portfolio-manager/) — Compares three allocation strategies, displays risk and fees, and lets an operator approve a specific basket of paper trades.
- [AI Hedge Fund Research Platform](ai-hedge-fund-research-platform/) — Carries a filing-based hypothesis through a backtest, independent review, and a recorded decision.

Each project directory includes a README and an implementation plan. The [repository implementation plan](PLAN.md) indexes all 21 projects and records the suggested build order and shared engineering conventions.
