#!/bin/sh
# The scanner receives one read-only image archive and downloads its public advisory DB.
set -eu
cd "$(dirname "$0")/.."
image=${1:-us-agentic-institutional-trading-platform-terminal:latest}
state=${DESK_STATE:-.state}
scanner=anchore/grype@sha256:661583704a253c0448ed63998b5ea2cd9d5a76ee71eedc4aed439b8ce3e93a1c
archive=$(mktemp -d)
mkdir -p "$state"
report=$(mktemp "$state/scan.XXXXXX")
trap 'rm -rf "$archive"; rm -f "$report"' EXIT
docker image save -o "$archive/image.tar" "$image"
docker run --rm --mount "type=bind,src=$archive/image.tar,dst=/scan/image.tar,readonly" "$scanner" docker-archive:/scan/image.tar -o json > "$report"
mv "$report" "$state/image-scan.json"
python3 - "$state/image-scan.json" <<'PY'
from collections import Counter
import json
from pathlib import Path
import sys

source = Path(sys.argv[1])
data = json.loads(source.read_text())
findings = data["matches"]
descriptor = data["descriptor"]
target = data["source"]["target"]
summary = {
    "scanner": descriptor["name"],
    "scanner_version": descriptor["version"],
    "advisory_database_built": descriptor["db"]["status"]["built"],
    "scanned_at": descriptor["timestamp"],
    "image_id": target["imageID"],
    "platform": f"{target['os']}/{target['architecture']}",
    "package_matches": dict(sorted(Counter(m["vulnerability"]["severity"] for m in findings).items())),
    "matches_with_available_fixes": dict(sorted(Counter(
        m["vulnerability"]["severity"] for m in findings if m["vulnerability"]["fix"]["state"] == "fixed"
    ).items())),
    "distinct_advisory_ids": len({m["vulnerability"]["id"] for m in findings}),
}
source.with_name("image-scan-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
print(json.dumps(summary["package_matches"], sort_keys=True))
PY
