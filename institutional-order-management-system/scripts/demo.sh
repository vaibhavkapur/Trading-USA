#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
cargo build --quiet --locked --bin institutional-oms
exec python3 scripts/demo.py --binary "${CARGO_TARGET_DIR:-target}/debug/institutional-oms"
