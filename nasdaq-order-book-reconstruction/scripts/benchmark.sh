#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
python3 scripts/fixture.py "$tmp/load.bin" --events 20000 --seed 7
python3 scripts/oracle.py "$tmp/load.bin" > "$tmp/reference.tsv"
build/itch-replay "$tmp/load.bin" > "$tmp/replay.tsv"
diff -q "$tmp/reference.tsv" "$tmp/replay.tsv"
tail -1 "$tmp/replay.tsv"
uname -sm
c++ --version | head -1
case "$(uname -s)" in
  Darwin) system_profiler SPHardwareDataType | grep -E 'Model Identifier:|Chip:|Total Number of Cores:|Memory:' ;;
  Linux) lscpu | grep -E '^Architecture:|^Model name:|^CPU\(s\):' ;;
esac
build/itch-bench "$tmp/load.bin" 5
