"""Execute the fixture against actual loopback peers and verify the transcript."""

import argparse
import json
from pathlib import Path
import tempfile

from peers import Peer, local_port

ROOT = Path(__file__).resolve().parents[1]


def run(binary, state):
    fixture = json.loads((ROOT / "fixtures/scenario.json").read_text())
    assert fixture["schema"] == 1
    port = local_port()
    previous = None
    for phase in ("before_restart", "after_restart"):
        with Peer(binary, "acceptor", state, port) as broker:
            broker.wait("started")
            with Peer(binary, "initiator", state, port) as oms:
                sessions = [peer.wait("logon") for peer in (oms, broker)]
                counters = [
                    int(event[key])
                    for event in sessions
                    for key in ("next_send", "next_receive")
                ]
                if previous:
                    assert all(new > old for new, old in zip(counters, previous)), (
                        counters
                    )
                    print("Both FIX peers resumed their persisted sequence numbers.")
                previous = counters
                for command, expected in fixture[phase]:
                    oms.send(command)
                    for name, exec_id, status, cum, leaves in expected:
                        e = oms.wait(name, exec=exec_id)
                        assert (e["status"], e["cum"], e["leaves"]) == (
                            status,
                            cum,
                            leaves,
                        ), e
                        print(
                            f"{name:9} {exec_id:9} status={status} cum={cum} leaves={leaves} avg={e['avg']}"
                        )
                if phase == "after_restart":
                    oms.send("METRICS")
                    met = oms.wait("metrics")
                    assert (met["reports"], met["duplicates"], met["rejects"]) == (
                        "3",
                        "2",
                        "1",
                    ), met
                    print(
                        "After restart: 3 applied reports, 2 duplicates, 1 rejection."
                    )
            broker.wait("logout")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--binary", type=Path, default=ROOT / "build/gateway")
    parser.add_argument(
        "--state", type=Path, help="new directory for retaining journals and wire logs"
    )
    args = parser.parse_args()
    if args.state:
        args.state.mkdir(parents=True, exist_ok=False)
        run(args.binary.resolve(), args.state)
    else:
        with tempfile.TemporaryDirectory() as state:
            run(args.binary.resolve(), state)
