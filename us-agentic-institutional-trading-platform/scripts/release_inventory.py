"""Scan repository inputs locally and export installed Python distribution license metadata."""

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FLAG = Path(__file__).resolve().parents[1]
patterns = [
    re.compile(rb"-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----"),
    re.compile(rb"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(rb"\bgh[pousr]_[A-Za-z0-9]{36,}\b"),
]


def main():
    files = subprocess.check_output(
        ["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=ROOT
    ).split(b"\0")
    checked = 0
    flagged = []
    for name in filter(None, files):
        p = ROOT / name.decode()
        if not p.is_file():
            continue
        data = p.read_bytes()
        if any(x.search(data) for x in patterns):
            flagged.append(str(p.relative_to(ROOT)))
        checked += 1
    script = """import importlib.metadata as m,json; print(json.dumps({d.metadata['Name']:{'version':d.version,'license':(d.metadata.get('License-Expression') or d.metadata.get('License') or 'unspecified').splitlines()[0][:200]} for d in m.distributions()}))"""
    licenses = {}
    for env in sorted(ROOT.glob("*/.venv/bin/python")):
        licenses[env.parents[2].name] = json.loads(
            subprocess.check_output([env, "-c", script])
        )
    vendor = ROOT / "fix-protocol-trading-gateway/vendor/quickfix-1.16.0.tar.gz"
    output = dict(
        files_scanned=checked,
        flagged_files=flagged,
        python_distributions=licenses,
        quickfix_archive_sha256=hashlib.sha256(vendor.read_bytes()).hexdigest(),
    )
    target = FLAG / ".state/release-inventory.json"
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(output, indent=2) + "\n")
    print(
        f"{checked} repository files scanned; {len(flagged)} credential-pattern matches; {len(licenses)} environments inventoried"
    )
    return bool(flagged)


if __name__ == "__main__":
    sys.exit(main())
