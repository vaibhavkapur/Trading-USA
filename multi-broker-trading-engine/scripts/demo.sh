#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
if [ -x .venv/bin/multi-broker ]; then
    exec .venv/bin/multi-broker demo
fi
exec uv run --frozen multi-broker demo
