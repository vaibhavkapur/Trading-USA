#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
if [ -x .venv/bin/python ]; then
  exec .venv/bin/python -m microstructure.cli replay "$@"
fi
exec python3 -m microstructure.cli replay "$@"
