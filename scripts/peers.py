"""Run independent FIX peers and wait for their JSON events with bounded timeouts."""

import json
import queue
import socket
import subprocess
import threading
import time


def local_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class Peer:
    def __init__(self, binary, role, state, port):
        self.proc = subprocess.Popen(
            [binary, role, str(state), str(port)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        self.events = queue.Queue()
        self.history = []
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()

    def _read(self):
        try:
            for line in self.proc.stdout:
                self.events.put(json.loads(line))
        finally:
            self.events.put(None)

    def send(self, line):
        self.proc.stdin.write(line + "\n")
        self.proc.stdin.flush()

    def wait(self, name, **fields):
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            try:
                item = self.events.get(timeout=max(0.01, deadline - time.monotonic()))
            except queue.Empty:
                break
            if item is None:
                break
            self.history.append(item)
            if item["event"] == name and all(
                item.get(k) == v for k, v in fields.items()
            ):
                return item
            if item["event"] == "fatal":
                break
        raise AssertionError(
            f"expected {name} {fields}, recent events {self.history[-8:]}"
        )

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if self.proc.poll() is None:
            if exc_type:
                self.proc.kill()
            else:
                self.send("QUIT")
        try:
            code = self.proc.wait(timeout=10)
        finally:
            if self.proc.poll() is None:
                self.proc.kill()
                self.proc.wait()
            self.proc.stdin.close()
            self.reader.join(2)
            self.proc.stdout.close()
        if exc_type is None and code:
            raise AssertionError(f"gateway exited {code}")
