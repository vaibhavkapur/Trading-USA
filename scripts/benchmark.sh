#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release >&2
cmake --build build --target scheduler_benchmark >&2
exec ./build/scheduler_benchmark
