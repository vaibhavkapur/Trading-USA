"""Compare local simulated market-making policies on the same received tape."""

import argparse
import json
import subprocess
import sys
import tempfile
from hashlib import sha256
from pathlib import Path

from .analytics import analyze
from .book import Session, load_tape
from .feeds import decimal_value

ROOT = Path(__file__).resolve().parents[2]
DEFAULTS = ROOT / "config" / "default.json"
FIXTURES = [ROOT / "fixtures" / (name + ".jsonl") for name in ("calm_deep", "volatile_thin")]


def settings(path):
    cfg = json.loads(path.read_text())
    if cfg["schema_version"] != 1:
        raise ValueError("unsupported config schema")
    for key, lower, upper in [
        ("half_spread_ticks", 1, 10**15),
        ("skew_ticks_at_limit", 0, 10**15),
        ("order_lots", 1, 10**15),
        ("inventory_cap_lots", 1, 10**15),
        ("cancel_ms", 0, 86400000),
        ("markout_ms", 1, 86400000),
        ("stale_ms", 1, 86400000),
    ]:
        if type(cfg[key]) is not int or not lower <= cfg[key] <= upper:
            raise ValueError(f"invalid config field {key}")
    if not 0 <= decimal_value(cfg["maker_fee_bps"]) <= 10000:
        raise ValueError("invalid maker fee")
    return cfg


def simulate(binary, wire, cfg, policy, queue):
    header = f"v1 {policy} {queue} " + " ".join(
        str(cfg[k])
        for k in (
            "half_spread_ticks",
            "skew_ticks_at_limit",
            "order_lots",
            "inventory_cap_lots",
            "cancel_ms",
        )
    )
    run = subprocess.run(
        [str(binary)], input="\n".join([header, *wire, ""]), text=True, capture_output=True
    )
    if run.returncode:
        raise ValueError(run.stderr.strip() or "core failed")
    return [json.loads(line) for line in run.stdout.splitlines()]


def write_json(path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n")


def export_fills(path, fills, metadata):
    import pyarrow as pa
    import pyarrow.parquet as pq

    schema = pa.schema(
        [
            ("v", pa.int32()),
            ("ts_ms", pa.int64()),
            ("order_id", pa.int64()),
            ("side", pa.string()),
            ("price_ticks", pa.int64()),
            ("lots", pa.int64()),
            ("position_lots", pa.int64()),
            ("ahead_lots", pa.int64()),
            ("cancel_pending", pa.bool_()),
            ("fee_usd", pa.string()),
            ("markout_usd", pa.string()),
        ],
        metadata={"simulated": "true", "run": json.dumps(metadata, sort_keys=True)},
    )
    pq.write_table(pa.Table.from_pylist(fills, schema=schema), path, compression="zstd")


def evaluate(paths, cfg, binary, policies, queues, out=None, parquet=False):
    result = {"schema_version": 1, "simulated": True, "config": cfg, "sessions": []}
    for i, path in enumerate(paths):
        meta, wire = load_tape(path, cfg["stale_ms"])
        session = Session.parse(meta)
        end = int(wire[-1].split()[0])
        record = dict(
            metadata=meta,
            tape_sha256=sha256(path.read_bytes()).hexdigest(),
            start_ts_ms=int(wire[0].split()[0]),
            end_ts_ms=end,
            runs=[],
        )
        result["sessions"].append(record)
        for policy in policies:
            for queue in queues:
                audit = simulate(binary, wire, cfg, policy, queue)
                stats, fills = analyze(audit, session, cfg, end)
                summary = dict(policy=policy, queue_model=queue, **stats)
                record["runs"].append(summary)
                if out is not None:
                    run_dir = out / f"session-{i + 1}" / f"{policy}-{queue}"
                    run_dir.mkdir(parents=True)
                    for name, rows in (("events", audit), ("fills", fills)):
                        with (run_dir / (name + ".jsonl")).open("w") as f:
                            for row in rows:
                                f.write(
                                    json.dumps(dict(simulated=True, **row), separators=(",", ":"))
                                    + "\n"
                                )
                    if parquet:
                        export_fills(
                            run_dir / "fills.parquet",
                            fills,
                            dict(
                                session=meta,
                                config=cfg,
                                tape_sha256=record["tape_sha256"],
                                policy=policy,
                                queue_model=queue,
                            ),
                        )
    if out is not None:
        write_json(out / "summary.json", result)
    return result


def display(result):
    cfg = result["config"]
    print(
        f"SIMULATED BTC/USD   inventory cap ±{cfg['inventory_cap_lots']} lots   "
        f"maker fee {cfg['maker_fee_bps']} bps   markout {cfg['markout_ms']} ms"
    )
    for s in result["sessions"]:
        m = s["metadata"]
        print(f"\n{m['regime']} | {m['source']} | {m['venue']} | {m['lot_btc']} BTC/lot")
        print(
            "policy  queue          fills  peak  end   realized USD  unrealized USD      fees USD       net USD    markout USD  marked"
        )
        for r in s["runs"]:
            print(
                f"{r['policy']:7} {r['queue_model']:13} {r['fills']:5} {r['peak_abs_lots']:5} "
                f"{r['final_lots']:4} {r['realized_gross_usd']:>14} {r['unrealized_usd']:>15} "
                f"{r['fees_usd']:>13} {r['net_usd']:>13} {str(r['markout_usd']):>14} "
                f"{r['marked_fills']:4}/{r['fills']}"
            )
            if r["resets"] or not r["final_mark_fresh"]:
                print(f"  feed resets {r['resets']} | final mark fresh {r['final_mark_fresh']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tapes", nargs="*", type=Path, default=FIXTURES)
    parser.add_argument("--config", type=Path, default=DEFAULTS)
    parser.add_argument("--core", type=Path, default=ROOT / "target" / "release" / "mm-replay")
    parser.add_argument("--policy", choices=["fixed", "skew", "both"], default="both")
    parser.add_argument("--queue", choices=["conservative", "optimistic", "both"], default="both")
    parser.add_argument(
        "--out", type=Path, help="write audit and ledger files into a new directory"
    )
    parser.add_argument("--json", action="store_true")
    parser.add_argument(
        "--parquet",
        action="store_true",
        help="also write typed Parquet fills (requires --out and PyArrow)",
    )
    args = parser.parse_args()
    if args.parquet and args.out is None:
        parser.error("--parquet requires --out")
    try:
        cfg = settings(args.config)
        policies = ["fixed", "skew"] if args.policy == "both" else [args.policy]
        queues = ["conservative", "optimistic"] if args.queue == "both" else [args.queue]

        def run(out):
            return evaluate(
                args.tapes, cfg, args.core.resolve(), policies, queues, out, args.parquet
            )

        if args.out is None:
            result = run(None)
        else:
            if args.out.exists():
                raise ValueError("output directory already exists")
            args.out.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
                stage = Path(tmp) / "run"
                stage.mkdir()
                result = run(stage)
                stage.rename(args.out)
        if args.json:
            print(json.dumps(result, sort_keys=True))
        else:
            display(result)
    except (ValueError, KeyError, OSError, ImportError, TypeError) as exc:
        print(json.dumps({"event": "replay_failed", "error": str(exc)}), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
