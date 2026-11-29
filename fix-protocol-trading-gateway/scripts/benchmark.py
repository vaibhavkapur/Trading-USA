"""Single outstanding order end-to-end timing with both durable journals enabled."""

import math
from pathlib import Path
import sys
import tempfile
from time import perf_counter_ns

from peers import Peer, local_port

binary = Path(
    sys.argv[1]
    if len(sys.argv) > 1
    else Path(__file__).resolve().parents[1] / "build/gateway"
)
with tempfile.TemporaryDirectory() as state:
    port = local_port()
    with Peer(binary, "acceptor", state, port) as broker:
        broker.wait("started")
        with Peer(binary, "initiator", state, port) as oms:
            oms.wait("logon")
            samples = []
            for i in range(105):
                ident = f"BENCH-{i}"
                start = perf_counter_ns()
                oms.send(f"v1 NEW {ident} XYZ BUY 1 100.00")
                oms.wait("execution", exec=ident + "-FILL", status="2", cum="1")
                if i >= 5:
                    samples.append((perf_counter_ns() - start) / 1e6)
            samples.sort()
            for percentile in (50, 95, 99):
                rank = math.ceil(percentile * len(samples) / 100)
                print(f"p{percentile} = {samples[rank - 1]:.3f} ms")
