import sys
import tempfile

from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from peers import Peer, local_port

with tempfile.TemporaryDirectory() as state:
    port = local_port()
    for attempt in range(2):
        with Peer(sys.argv[1], "acceptor", state, port) as broker:
            broker.wait("started")
            with Peer(sys.argv[1], "initiator", state, port) as oms:
                hello = oms.wait("logon")
                assert int(hello["next_send"]) > (2 if attempt else 0)
                broker.wait("logon")
                oms.send("PING")
                broker.wait("admin", type="1")
                oms.wait("admin", type="0")
            broker.wait("logout")
