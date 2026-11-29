#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
cargo build --release --locked --offline --quiet
PYTHONPATH=src exec python3 -m mm.replay "$@"
