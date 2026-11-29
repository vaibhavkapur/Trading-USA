#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
cargo bench --locked --bench decisions
