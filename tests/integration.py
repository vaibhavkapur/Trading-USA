"""Exercise the public CLI including prefixes, corrupt records and seeded sessions."""

import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from fixture import sample, workload
from oracle import replay


def main(executable):
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "replay.bin"

        def run(data, *args):
            path.write_bytes(data)
            return subprocess.run(
                [executable, str(path), *args], text=True, capture_output=True, check=False
            )

        def reject(data, reason, *args):
            result = run(data, *args)
            assert result.returncode == 1, result
            assert result.stderr.startswith(f"error\t1\t{reason}\t"), result.stderr
            assert "checkpoint\t" not in result.stdout
            return result.stderr

        s = sample()
        data = s.binary()
        expected = (ROOT / "fixtures/expected.tsv").read_text()
        file_hash = expected.splitlines()[-1].split("\t")[-2]
        for _ in range(2):
            result = run(data, "--expect-hash", file_hash)
            assert result.returncode == 0 and result.stdout == expected, result
        for seed in (0, 7, 42):
            data = workload(1200, seed).binary()
            result = run(data)
            assert result.returncode == 0, result.stderr
            assert result.stdout.splitlines() == list(replay(data))

        frames = s.frames

        def edit(index, start, replacement):
            frame = bytearray(frames[index])
            frame[2 + start : 2 + start + len(replacement)] = replacement
            return b"".join([*frames[:index], frame, *frames[index + 1 :]]) + b"\0\0"

        reject(edit(5, 0, b"?"), "unknown_type")
        reject(edit(5, 5, b"\xff" * 6), "timestamp_out_of_range")
        reject(edit(5, 19, b"?"), "invalid_indicator")
        reject(edit(5, 20, bytes(4)), "zero_shares")
        reject(edit(5, 24, b"BETA    "), "symbol_mismatch")
        reject(edit(9, 11, bytes(8)), "unknown_order")
        reject(edit(9, 1, b"\0\2"), "order_locate_mismatch")
        reject(edit(9, 19, struct.pack(">I", 101)), "excess_reduction")
        reject(edit(0, 11, b"C"), "invalid_session_transition")
        reject(b"".join(frames[:-1]) + bytes(2), "missing_session_close")
        reject(s.binary()[:-2], "missing_terminator")
        reject(s.binary()[:-1], "truncated_length")
        reject(s.binary() + b"x", "trailing_data")
        reject(b"\xff\xff", "oversize_frame")
        diagnostic = reject(s.binary()[:-3], "truncated_payload")
        assert diagnostic.split()[-2:] == [str(len(frames)), str(sum(map(len, frames[:-1])))]
        # A complete, missing non-displayed trade may be invisible to book invariants.
        reject(
            b"".join(frames[:12] + frames[13:]) + bytes(2),
            "file_hash_mismatch",
            "--expect-hash",
            file_hash,
        )


if __name__ == "__main__":
    main(sys.argv[1])
