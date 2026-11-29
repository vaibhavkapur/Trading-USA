import subprocess
import sys
import tempfile

from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from peers import Peer, local_port  # noqa: E402

with tempfile.TemporaryDirectory() as state:
    port = local_port()
    for attempt in range(2):
        if attempt:
            # Simulate a nonstop session created before this UTC day.
            for creation in Path(state).glob("*/*.session"):
                creation.write_text("20200101-00:00:00")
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

    seq_file = next((Path(state) / "acceptor").glob("*.seqnums"))
    seq_file.rename(seq_file.with_suffix(".missing"))
    result = subprocess.run(
        [sys.argv[1], "acceptor", state, str(port)], capture_output=True
    )
    assert result.returncode and b"incomplete session store" in result.stdout
