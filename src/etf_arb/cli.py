"""Local replay command. Publish complete deterministic runs as a directory."""

import argparse
import hashlib
import json
import sys
import sysconfig
from pathlib import Path
from tempfile import TemporaryDirectory

from .dashboard import dashboard
from .feed import InputError
from .report import build_report, json_text


def publish(report, output):
    contents = {"report.json": json_text(report), "dashboard.html": dashboard(report)}
    digest = hashlib.sha256()
    for content in contents.values():
        digest.update(content.encode())
    output.mkdir(parents=True, exist_ok=True)
    target = output / digest.hexdigest()[:16]
    with TemporaryDirectory(dir=output) as staging:
        run = Path(staging) / "run"
        run.mkdir()
        for name, content in contents.items():
            (run / name).write_text(content, encoding="utf-8")
        try:
            run.rename(target)
        except OSError:
            if not target.is_dir():
                raise
            if not all(
                (target / name).read_text(encoding="utf-8") == content
                for name, content in contents.items()
            ):
                raise InputError(
                    f"existing results differ: {target}; select a new output directory"
                )
    return target


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Run a synthetic ETF session and sensitivity experiments."
    )
    source = Path(__file__).resolve().parents[2]
    data = Path(sysconfig.get_path("data")) / "share" / "etf-arbitrage-simulator"
    source_tree = (
        Path(__file__).resolve().parent.parent.name == "src"
        and (source / "pyproject.toml").is_file()
    )
    parser.add_argument(
        "--feed",
        type=Path,
        default=source / "fixtures/session.json" if source_tree else data / "session.json",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=source / "config/base.json" if source_tree else data / "base.json",
    )
    parser.add_argument("--output", type=Path, default=Path("output"))
    args = parser.parse_args(argv)
    try:
        report = build_report(args.feed, args.config)
        target = publish(report, args.output)
    except (ValueError, ArithmeticError, OSError) as exc:
        print(
            json.dumps({"schema_version": 1, "event": "replay_failed", "error": str(exc)}),
            file=sys.stderr,
        )
        return 2
    print(
        json_text(
            {
                "schema_version": 1,
                "event": "replay_complete",
                "directory": str(target.resolve()),
                **report["summary"],
            }
        ),
        end="",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
