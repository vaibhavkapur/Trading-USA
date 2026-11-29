"""Reference replay for valid fixtures using an insertion-ordered flat order map."""

import struct
import sys
from pathlib import Path


def digest(data):
    value = 0xCBF29CE484222325
    for byte in data:
        value = ((value ^ byte) * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return f"{value:016x}"


def replay(data):
    orders, names = {}, {}
    offset = seq = skipped = 0
    yield "itch-replay\t1"
    while True:
        (size,) = struct.unpack_from(">H", data, offset)
        offset += 2
        if not size:
            if offset != len(data):
                raise ValueError("trailing data")
            break
        msg = data[offset : offset + size]
        if len(msg) != size:
            raise ValueError("short payload")
        offset += size
        seq += 1
        kind = chr(msg[0])
        loc = int.from_bytes(msg[1:3], "big")
        ns = int.from_bytes(msg[5:11], "big")
        body = msg[11:]
        fields = [seq, ns, kind, loc]
        if kind == "S":
            yield line("session", *fields, body.decode())
        elif kind == "R":
            names[loc] = body[:8].decode().rstrip()
            yield line("directory", *fields, names[loc])
        elif kind in "AFEXCDU":
            (ref,) = struct.unpack_from(">Q", body)
            if kind in "AF":
                side, shares, stock, price = struct.unpack_from(">cI8sI", body, 8)
                assert stock.decode().rstrip() == names[loc]
                orders[ref] = [loc, side.decode(), price, shares, body[25:].decode().rstrip()]
            elif kind == "U":
                new, shares, price = struct.unpack_from(">QII", body, 8)
                _, side, _, _, mpid = orders.pop(ref)
                orders[new] = [loc, side, price, shares, mpid]
            elif kind == "D":
                del orders[ref]
            else:
                (shares,) = struct.unpack_from(">I", body, 8)
                orders[ref][3] -= shares
                assert orders[ref][3] >= 0
                if orders[ref][3] == 0:
                    del orders[ref]
            quote = []
            for side, best in [("B", max), ("S", min)]:
                levels = {}
                for lcode, direction, price, shares, _ in orders.values():
                    if (loc, side) == (lcode, direction):
                        levels[price] = levels.get(price, 0) + shares
                price = best(levels) if levels else "-"
                quote.extend((price, levels.get(price, 0)))
            yield line("top", *fields, names[loc], *quote)
        elif kind in "PQ":
            if kind == "P":
                shares, _, price, match = struct.unpack_from(">I8sIQ", body, 9)
            else:
                shares, _, price, match, _ = struct.unpack(">Q8sIQc", body)
            yield line("trade", *fields, names[loc], shares, price, match)
        elif kind == "B":
            yield line("break", *fields, names[loc], int.from_bytes(body, "big"))
        elif kind in "HYLVWKJhINO":
            skipped += 1
        else:
            raise ValueError(f"unknown type {kind}")
    rows = []
    for loc in sorted(names):
        rows.append(line("stock", loc, names[loc]))
        # Stable sort preserves arrival priority at equal prices.
        group = [(ref, *order[1:]) for ref, order in orders.items() if order[0] == loc]
        for ref, side, price, qty, mpid in sorted(group, key=lambda o: (o[1], o[2])):
            rows.append(line(side, price, ref, qty, mpid))
    state = "".join(row + "\n" for row in rows).encode()
    yield line("checkpoint", seq, offset, len(orders), skipped, digest(data), digest(state))


def line(*fields):
    return "\t".join(map(str, fields))


if __name__ == "__main__":
    print("\n".join(replay(Path(sys.argv[1]).read_bytes())))
