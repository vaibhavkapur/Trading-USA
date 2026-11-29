#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
"${CLANG_FORMAT:-clang-format}" --dry-run --Werror src/*.cpp src/*.hpp tests/*.cpp
"${RUFF:-ruff}" format --check scripts tests
"${RUFF:-ruff}" check scripts tests
