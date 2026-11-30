FROM ghcr.io/astral-sh/uv:0.13.10@sha256:a3ea1357342c1a4bf9a0c53a3deb1b55379aefa037338d8113d5771efa01774f AS uv
FROM rust:1.99.0-bookworm@sha256:114c7a4425406451c2866b6aafe69fe29b1b298832db1277d411ac73c82d04d6 AS rust
FROM python:3.12.15-bookworm@sha256:14a4933e6cef421424f7a66d89a3f4eafcbd0d90e0a822251f298e05132dc735 AS build
COPY --from=uv /uv /usr/local/bin/uv
COPY --from=rust /usr/local/cargo /usr/local/cargo
COPY --from=rust /usr/local/rustup /usr/local/rustup
ENV CARGO_HOME=/usr/local/cargo RUSTUP_HOME=/usr/local/rustup PATH=/usr/local/cargo/bin:$PATH UV_PYTHON_DOWNLOADS=never
RUN apt-get update && apt-get install -y --no-install-recommends cmake clang libsqlite3-dev patch && rm -rf /var/lib/apt/lists/*
ENV CC=clang CXX=clang++
WORKDIR /app
COPY agentic-trading-platform agentic-trading-platform/
COPY ai-financial-research-agent ai-financial-research-agent/
COPY ai-hedge-fund-research-platform ai-hedge-fund-research-platform/
COPY ai-portfolio-manager ai-portfolio-manager/
COPY crypto-market-making-simulator crypto-market-making-simulator/
COPY earnings-analysis-agent earnings-analysis-agent/
COPY etf-arbitrage-simulator etf-arbitrage-simulator/
COPY execution-management-system execution-management-system/
COPY fix-protocol-trading-gateway fix-protocol-trading-gateway/
COPY institutional-order-management-system institutional-order-management-system/
COPY market-microstructure-analytics market-microstructure-analytics/
COPY multi-broker-trading-engine multi-broker-trading-engine/
COPY nasdaq-order-book-reconstruction nasdaq-order-book-reconstruction/
COPY options-strategy-engine options-strategy-engine/
COPY pre-trade-risk-engine pre-trade-risk-engine/
COPY prediction-market-analytics prediction-market-analytics/
COPY quantitative-backtesting-platform quantitative-backtesting-platform/
COPY smart-order-routing-engine smart-order-routing-engine/
COPY statistical-arbitrage-platform statistical-arbitrage-platform/
COPY transaction-cost-analysis-engine transaction-cost-analysis-engine/
WORKDIR /app/us-agentic-institutional-trading-platform
COPY us-agentic-institutional-trading-platform/pyproject.toml us-agentic-institutional-trading-platform/uv.lock ./
COPY us-agentic-institutional-trading-platform/scripts/bootstrap.py scripts/bootstrap.py
RUN python scripts/bootstrap.py python
RUN python scripts/bootstrap.py native
# Retain the compiled workers, fixtures, Python interpreter and their pinned environments.
COPY us-agentic-institutional-trading-platform/scripts/trim_build.py scripts/trim_build.py
RUN python scripts/trim_build.py
FROM python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends libstdc++6 libsqlite3-0 libgomp1 tzdata && rm -rf /var/lib/apt/lists/*
COPY --from=build /app /app
WORKDIR /app/us-agentic-institutional-trading-platform
COPY us-agentic-institutional-trading-platform/ ./
ENV TRADING_MODE=simulation DESK_STATE=/data PYTHONDONTWRITEBYTECODE=1
RUN groupadd -g 10001 desk && useradd -u 10001 -g desk --create-home desk && install -d -o desk -g desk /data
USER desk
CMD [".venv/bin/python","-m","desk.cli","serve","--host","0.0.0.0"]
