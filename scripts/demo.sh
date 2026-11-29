#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release >&2
cmake --build build >&2
exec python3 scripts/replay.py "$@"
