#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
if [ -x .venv/bin/market-lab ]; then
    exec .venv/bin/market-lab demo "$@"
fi
exec uv run --locked market-lab demo "$@"
