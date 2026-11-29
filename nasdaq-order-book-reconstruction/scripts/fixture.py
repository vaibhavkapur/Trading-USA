"""Deterministic synthetic ITCH 5.0 session writer. No market data inputs."""

import argparse
import random
import struct
from pathlib import Path


class Session:
    def __init__(self):
        self.frames = []

    def put(self, kind, locate, body):
        seq = len(self.frames)
        timestamp = 34_200_000_000_000 + seq * 137
        header = struct.pack(">cHH", kind.encode(), locate, seq % 65536)
        payload = header + timestamp.to_bytes(6, "big") + body
        self.frames.append(struct.pack(">H", len(payload)) + payload)

    def directory(self, locate, symbol):
        self.put(
            "R",
            locate,
            struct.pack(
                ">8sccIcc2scccccIc",
                symbol,
                b"Q",
                b"N",
                100,
                b"N",
                b"C",
                b"Z ",
                b"T",
                b"N",
                b"N",
                b"1",
                b"N",
                0,
                b"N",
            ),
        )

    def add(self, locate, ref, side, qty, stock, price, mpid=b""):
        body = struct.pack(">QcI8sI", ref, side, qty, stock, price)
        self.put("F" if mpid else "A", locate, body + mpid)

    def binary(self):
        return b"".join(self.frames) + b"\0\0"


def sample():
    s = Session()
    alpha, beta = b"ALFA    ", b"BETA    "
    ref = 2**56 + 1
    s.put("S", 0, b"O")
    s.directory(1, alpha)
    s.directory(2, beta)
    s.put("S", 0, b"S")
    s.put("S", 0, b"Q")
    s.add(1, ref, b"B", 100, alpha, 1000100)
    s.add(1, ref + 1, b"B", 75, alpha, 1000100, b"DEMO")
    s.add(1, ref + 2, b"S", 50, alpha, 1000300)
    s.add(2, ref + 3, b"S", 12, beta, 290000)
    s.put("E", 1, struct.pack(">QIQ", ref, 30, 1001))
    s.put("C", 1, struct.pack(">QIQcI", ref + 2, 15, 1002, b"N", 1000200))
    s.put("X", 1, struct.pack(">QI", ref + 1, 25))
    s.put("P", 1, struct.pack(">QcI8sIQ", 0, b"B", 9, alpha, 1000150, 1003))
    s.put("Q", 2, struct.pack(">Q8sIQc", 0, beta, 290000, 1004, b"O"))
    s.put("B", 1, struct.pack(">Q", 1003))
    s.put("U", 1, struct.pack(">QQII", ref, ref + 4, 40, 1000100))
    s.put("D", 2, struct.pack(">Q", ref + 3))
    s.put("E", 1, struct.pack(">QIQ", ref + 2, 35, 1005))
    s.put("Y", 1, alpha + b"0")
    s.put("S", 0, b"M")
    s.put("S", 0, b"E")
    s.put("S", 0, b"C")
    return s


def workload(count, seed):
    rng = random.Random(seed)
    s = Session()
    stock = b"LOAD    "
    s.put("S", 0, b"O")
    s.directory(1, stock)
    live = []
    next_ref = 1
    for i in range(count):
        op = rng.choice("AECXDU") if live else "A"
        if len(live) < 64 and rng.random() < 0.55:
            op = "A"
        price = 1000000 + rng.randrange(32)
        qty = rng.randint(1, 1000)
        if op == "A":
            s.add(1, next_ref, rng.choice([b"B", b"S"]), qty, stock, price)
            live.append((next_ref, qty))
            next_ref += 1
            continue
        index = rng.randrange(len(live))
        ref, remaining = live[index]
        if op == "U":
            s.put(op, 1, struct.pack(">QQII", ref, next_ref, qty, price))
            live[index] = (next_ref, qty)
            next_ref += 1
        elif op == "D":
            s.put(op, 1, struct.pack(">Q", ref))
            live.pop(index)
        else:
            removed = rng.randint(1, remaining)
            body = struct.pack(">QI", ref, removed)
            if op in "EC":
                body += struct.pack(">Q", i + 1)
            if op == "C":
                body += struct.pack(">cI", b"Y", price)
            s.put(op, 1, body)
            if removed == remaining:
                live.pop(index)
            else:
                live[index] = (ref, remaining - removed)
    s.put("S", 0, b"C")
    return s


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--events", type=int)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    data = sample() if args.events is None else workload(args.events, args.seed)
    args.output.write_bytes(data.binary())
