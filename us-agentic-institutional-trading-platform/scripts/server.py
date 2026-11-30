"""Hold a localhost health probe and a PID with an exact child command identity."""

import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
state = Path(os.getenv("DESK_STATE", ROOT / ".state"))
state.mkdir(parents=True, exist_ok=True)
action, port = sys.argv[1:]
port = str(int(port))
pidfile = state / ("server-" + port + ".pid")
args = [str(ROOT / ".venv/bin/python"), "-m", "desk.cli", "serve", "--port", port]


def owned(pid):
    p = subprocess.run(
        ["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True
    )
    return p.returncode == 0 and p.stdout.strip() == " ".join(args)


if pidfile.exists():
    pid = int(pidfile.read_text())
    if owned(pid):
        if action == "stop":
            os.kill(pid, signal.SIGTERM)
            for _ in range(100):
                if not owned(pid):
                    break
                time.sleep(0.05)
            if owned(pid):
                raise SystemExit(
                    "Server is still draining. Retry make down after jobs finish."
                )
            pidfile.unlink()
            print("Stopped terminal. State retained.")
        else:
            print(f"Terminal running at http://127.0.0.1:{port}")
        raise SystemExit(0)
    pidfile.unlink()
if action == "start":
    with (state / "server.log").open("ab") as log:
        proc = subprocess.Popen(
            args, cwd=ROOT, start_new_session=True, stdout=log, stderr=log
        )
    for _ in range(100):
        if proc.poll() is not None:
            raise SystemExit(f"Terminal failed to start. See {state / 'server.log'}")
        try:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/api/v1/health/ready", timeout=0.5
            ) as res:
                if res.status == 200:
                    pidfile.write_text(str(proc.pid))
                    print(f"Terminal running at http://127.0.0.1:{port}")
                    break
        except OSError:
            time.sleep(0.1)
    else:
        proc.terminate()
        raise SystemExit("Readiness check failed")
