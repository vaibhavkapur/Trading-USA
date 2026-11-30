import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HOME = Path(__file__).resolve().parents[1]
MONOREPO = HOME.parent
STATE = Path(os.getenv("DESK_STATE", HOME / ".state")).resolve()
ACCOUNT = "SIM-USD"
START_MS = 1759761000000  # 2025-10-06 14:30 UTC
INITIAL_CASH = 10000000


def canonical(value):
    return json.dumps(
        value,
        separators=(",", ":"),
        sort_keys=True,
        ensure_ascii=False,
        allow_nan=False,
    )


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as f:
        json.dump(value, f, indent=2, ensure_ascii=False, allow_nan=False)
        f.write("\n")
    os.replace(f.name, path)


class DeskError(ValueError):
    def __init__(self, code, message=None):
        self.code = code
        super().__init__(message or code)


def require(condition, code):
    if not condition:
        raise DeskError(code)


def worker(component, args, *, stdin=None, src=False, timeout=90):
    cwd = MONOREPO / component
    # Only local build/runtime settings cross the worker boundary.
    env = {
        k: os.environ[k]
        for k in ("PATH", "SYSTEMROOT", "LANG", "TMPDIR")
        if k in os.environ
    }
    env.update(
        OPENBLAS_NUM_THREADS="1",
        OMP_NUM_THREADS="1",
        PYTHONNOUSERSITE="1",
        LC_ALL="C",
        TZ="UTC",
    )
    if src:
        env["PYTHONPATH"] = str(cwd / "src")  # sibling's documented module invocation
    argv = [sys.executable if x == "{python}" else str(x) for x in args]
    try:
        p = subprocess.run(
            argv,
            cwd=cwd,
            env=env,
            input=None if stdin is None else canonical(stdin),
            text=True,
            capture_output=True,
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise DeskError("COMPONENT_UNAVAILABLE", f"{component}: {exc}") from exc
    if p.returncode:
        raise DeskError(
            "COMPONENT_FAILED", f"{component}: {p.stderr[-900:] or p.stdout[-400:]}"
        )
    return p.stdout
