#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
run() { cargo run --quiet --locked -- "$@"; }
output=$(mktemp -d "${TMPDIR:-/tmp}/pre-trade-risk.XXXXXX")
run replay fixtures/session.json "$output/session.sqlite" > "$output/decisions.txt"
diff -u fixtures/expected.txt "$output/decisions.txt"
cat "$output/decisions.txt"
run burst
printf 'Review this run with\n  cargo run --locked -- serve "%s/session.sqlite"\n' "$output"
