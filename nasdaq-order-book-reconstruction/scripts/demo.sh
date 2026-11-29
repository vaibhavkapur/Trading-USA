#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
build/itch-replay fixtures/session.bin --expect-hash c2ae04681802beb5 > "$tmp/native.tsv"
diff -u fixtures/expected.tsv "$tmp/native.tsv"
cat "$tmp/native.tsv"
python3 -c 'from pathlib import Path; import sys; Path(sys.argv[1]).write_bytes(Path("fixtures/session.bin").read_bytes()[:-3])' "$tmp/broken.bin"
if build/itch-replay "$tmp/broken.bin" > "$tmp/partial" 2> "$tmp/error"; then
    echo 'Truncated fixture unexpectedly accepted' >&2
    exit 1
else
    status=$?
    test "$status" = 1
fi
grep 'truncated_payload' "$tmp/error"
