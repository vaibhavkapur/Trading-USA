"""Independent wire peer for FIX sequence recovery and rejection regression tests."""

from datetime import datetime, timezone
from pathlib import Path
import socket
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from peers import Peer, local_port  # noqa: E402

SOH = b"\x01"


def utc():
    return datetime.now(timezone.utc).strftime("%Y%m%d-%H:%M:%S")


def frame(body):
    prefix = b"8=FIX.4.4\x019=" + str(len(body)).encode() + SOH + body
    return prefix + f"10={sum(prefix) % 256:03}".encode() + SOH


class Wire:
    def __init__(self, sock):
        self.sock = sock
        self.buf = b""

    def send(self, kind, seq, body="", header=""):
        data = f"35={kind}|34={seq}|49=OMS|52={utc()}|56=SIM|{header}{body}"
        self.sock.sendall(frame(data.encode().replace(b"|", SOH)))

    def read(self):
        while self.buf.count(SOH) < 2:
            self.more()
        begin, length, rest = self.buf.split(SOH, 2)
        assert begin == b"8=FIX.4.4" and length.startswith(b"9=")
        end = len(self.buf) - len(rest) + int(length[2:])
        while len(self.buf) < end + 7:
            self.more()
        packet, self.buf = self.buf[: end + 7], self.buf[end + 7 :]
        assert packet[end:] == f"10={sum(packet[:end]) % 256:03}".encode() + SOH
        return dict(field.split("=", 1) for field in packet[:-1].decode().split("\x01"))

    def more(self):
        part = self.sock.recv(4096)
        assert part, "unexpected disconnect"
        self.buf += part

    def expect(self, kind, **fields):
        msg = self.read()
        while msg["35"] == "0" and kind != "0":
            msg = self.read()
        assert msg["35"] == kind and all(msg.get(k) == v for k, v in fields.items()), (
            msg
        )
        return msg


def recover(binary, state):
    port = local_port()
    packet = (
        (ROOT / "fixtures/new-order.fix")
        .read_text()
        .strip()
        .replace("|", "\x01")
        .encode()
    )
    _, _, payload = packet.split(SOH, 2)
    assert frame(payload[:-7]) == packet, "invalid committed BodyLength or CheckSum"
    order = (
        payload[:-7]
        .decode()
        .split("56=SIM\x01", 1)[1]
        .replace("\x01", "|")
        .replace("20260102-14:30:00", utc())
    )
    with Peer(binary, "acceptor", state, port) as broker:
        broker.wait("started")
        with socket.create_connection(("127.0.0.1", port), timeout=6) as sock:
            w = Wire(sock)
            w.send("A", 1, "98=0|108=30|")
            w.expect("A", **{"34": "1"})
            w.send("D", 2, order)
            w.expect("8", **{"34": "2", "17": "WIRE-ACK"})
            w.expect("8", **{"34": "3", "17": "WIRE-FILL", "14": "40"})
        # TCP EOF without Logout, then an acceptor process restart.
        broker.wait("logout")
    with Peer(binary, "acceptor", state, port) as broker:
        broker.wait("started")
        with socket.create_connection(("127.0.0.1", port), timeout=6) as sock:
            w = Wire(sock)
            w.send("A", 3, "98=0|108=30|")
            w.expect("A", **{"34": "4"})
            w.send("2", 4, "7=1|16=3|")
            w.expect("4", **{"34": "1", "36": "2", "123": "Y", "43": "Y"})
            for seq, exec_id in ((2, "WIRE-ACK"), (3, "WIRE-FILL")):
                replay = w.expect("8", **{"34": str(seq), "43": "Y", "17": exec_id})
                assert replay["122"] <= replay["52"]
            # Hold sequence 6 until a GapFill advances the next expected number to 6.
            w.send("1", 6, "112=after-gap|")
            w.expect("2", **{"7": "5"})
            w.send("4", 5, "123=Y|36=6|", f"43=Y|122={utc()}|")
            w.expect("0", **{"112": "after-gap"})
            w.send("D", 7, order.replace("54=1|", ""))
            w.expect("3", **{"45": "7", "371": "54"})
            w.send(
                "D",
                8,
                order.replace("11=WIRE|", "11=REJECT|").replace("55=XYZ|", "55=OTHER|"),
            )
            w.expect("8", **{"11": "REJECT", "150": "8", "39": "8"})
            w.send("D", 9, order)
            w.expect("8", **{"17": "WIRE-ACK"})
            w.expect("8", **{"17": "WIRE-FILL", "14": "40"})
            w.send("F", 10, f"11=UNKNOWN|41=NONE|55=XYZ|54=1|38=100|60={utc()}|")
            w.expect("9", **{"11": "UNKNOWN", "102": "1", "434": "1"})
            w.send("D", 11, order.replace("38=100|", "38=101|"))
            w.expect("j", **{"379": "WIRE"})
            w.send("5", 12)
            w.expect("5")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        recover(sys.argv[1], directory)
