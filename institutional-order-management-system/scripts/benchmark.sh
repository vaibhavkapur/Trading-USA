#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
exec cargo run --quiet --release --locked --example throughput -- "${1:-250}"
