"""Optional bounded, receive-only socket capture. Files are opened exclusively."""

import argparse
import json
import sys
import time
from pathlib import Path

from .book import Session, Stream
from .feeds import subscription


def capture(venue, path, seconds, stale_ms=2000, connect=None):
    if connect is None:
        from websockets.sync.client import connect
    url, messages = subscription(venue)
    meta = dict(
        schema_version=1,
        venue=venue,
        product="BTC/USD",
        source="public_capture",
        regime="unclassified",
        tick_usd="0.01" if venue == "coinbase" else "0.1",
        lot_btc="0.00000001",
        seed=None,
        entitlement="local capture; operator-managed rights",
    )
    deadline = time.monotonic() + seconds
    stream = Stream(Session.parse(meta), stale_ms)
    received = False
    with path.open("x") as f:

        def write(row):
            f.write(json.dumps(row, separators=(",", ":")) + "\n")
            f.flush()

        write(meta)
        backoff = 1
        while time.monotonic() < deadline:
            try:
                with connect(
                    url,
                    open_timeout=min(5, deadline - time.monotonic()),
                    close_timeout=1,
                    max_size=32 * 1024 * 1024,
                ) as ws:
                    for m in messages:
                        ws.send(json.dumps(m))
                    first = time.monotonic()
                    while time.monotonic() < deadline:
                        try:
                            raw = ws.recv(
                                timeout=min(stale_ms / 1000, max(0, deadline - time.monotonic()))
                            )
                        except TimeoutError:
                            if time.monotonic() >= deadline:
                                break
                            raise ValueError("feed_timeout") from None
                        if isinstance(raw, bytes):
                            raw = raw.decode("utf-8")
                        row = dict(ts_ms=time.time_ns() // 1000000, frame=raw)
                        write(row)
                        events = stream.ingest(row)
                        if any(" reset " in e for e in events):
                            raise ValueError(
                                next(e.split(" reset ")[1] for e in events if " reset " in e)
                            )
                        if stream.last_book is not None:
                            received, backoff = True, 1
                        elif time.monotonic() - first > stale_ms / 1000:
                            raise ValueError("snapshot_timeout")
            except (
                OSError,
                TimeoutError,
                ValueError,
                EOFError,
                RuntimeError,
                ConnectionFailure,
            ) as exc:
                row = dict(ts_ms=time.time_ns() // 1000000, disconnect=True)
                write(row)
                stream.ingest(row)
                print(
                    json.dumps({"event": "reconnect", "venue": venue, "reason": str(exc)}),
                    file=sys.stderr,
                )
                time.sleep(min(backoff, max(0, deadline - time.monotonic())))
                backoff = min(16, backoff * 2)
    if not received:
        raise ValueError("capture ended without a valid snapshot")


try:
    from websockets.exceptions import WebSocketException as ConnectionFailure
except ImportError:

    class ConnectionFailure(Exception):
        pass


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("venue", choices=["coinbase", "kraken"])
    p.add_argument("file", type=Path)
    p.add_argument("--seconds", type=int, default=30)
    args = p.parse_args()
    if not 1 <= args.seconds <= 3600:
        p.error("--seconds must be 1..3600")
    try:
        capture(args.venue, args.file, args.seconds)
    except (ImportError, OSError, ValueError) as err:
        p.exit(1, f"capture: {err}\n")
