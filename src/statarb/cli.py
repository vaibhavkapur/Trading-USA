import argparse
import json
import os
import sys
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

from .config import load_config
from .data import load_tape
from .evaluate import experiment


def format_time(value):
    if isinstance(value, datetime):
        return value.isoformat().replace("+00:00", "Z")
    raise TypeError(f"unsupported report value {type(value).__name__}")


def publish(path: Path, report) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as out:
        temporary = Path(out.name)
    try:
        with temporary.open("w") as out:
            json.dump(
                asdict(report),
                out,
                default=format_time,
                sort_keys=True,
                allow_nan=False,
                separators=(",", ":"),
            )
            out.write("\n")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Run the synthetic walk-forward pairs experiment")
    parser.add_argument("--fixtures", type=Path, default=Path("fixtures"))
    parser.add_argument("--config", type=Path, default=Path("config/demo.json"))
    parser.add_argument("--output", type=Path, default=Path("runs/report.json"))
    args = parser.parse_args(argv)
    try:
        inputs = (args.config, args.fixtures / "sessions.jsonl", args.fixtures / "manifest.json")
        if args.output.resolve() in {path.resolve() for path in inputs}:
            raise ValueError("report destination collides with an input")
        cfg = load_config(args.config)
        manifest, tape = load_tape(args.fixtures)
        report = experiment(manifest, tape, cfg)
        publish(args.output, report)
    except (OSError, ValueError, TypeError, KeyError) as error:
        print(json.dumps({"event": "experiment_failed", "detail": str(error)}), file=sys.stderr)
        return 2
    for i, fold in enumerate(report.folds, 1):
        print(
            f"{fold.role} {i} | formation {fold.formation[0].date()}..{fold.formation[1].date()}"
            f" | evaluation {fold.evaluation[0].date()}..{fold.evaluation[1].date()}"
        )
        for trial in fold.trials:
            m = trial.metrics
            print(
                f"  {trial.run.strategy:8} {trial.run.cost_multiplier}x  gross ${m['gross_pnl_cents'] / 100:,.2f}"
                f"  net ${m['net_pnl_cents'] / 100:,.2f}  drawdown ${m['max_drawdown_cents'] / 100:,.2f}"
            )
    print(f"Validation selected {report.selected_strategy}. Report written to {args.output}")
    print(
        json.dumps(
            {
                "event": "experiment_completed",
                "schema_version": 1,
                "fixture_sha256": manifest["sha256"],
                "report": str(args.output),
            }
        ),
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
