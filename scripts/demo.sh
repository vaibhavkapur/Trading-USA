#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
if [ -x .venv/bin/tca ]; then exec .venv/bin/tca analyze "$@"; fi
exec tca analyze "$@"
