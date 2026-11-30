"""Build each native interface and install sibling packages in isolated environments."""

import argparse
import os
import shutil
import sys
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
LOCKED = (
    "agentic-trading-platform",
    "ai-portfolio-manager",
    "multi-broker-trading-engine",
    "prediction-market-analytics",
    "statistical-arbitrage-platform",
)
PIP = (
    "market-microstructure-analytics",
    "ai-financial-research-agent",
    "transaction-cost-analysis-engine",
)
NATIVE = (
    "nasdaq-order-book-reconstruction",
    "execution-management-system",
    "fix-protocol-trading-gateway",
)
RUST = (
    "institutional-order-management-system",
    "pre-trade-risk-engine",
    "smart-order-routing-engine",
    "crypto-market-making-simulator",
)


def build(group):
    uv = os.getenv("UV") or shutil.which("uv")
    if not uv and group in ("all", "python"):
        tooling = Path(__file__).resolve().parents[1] / ".local/tooling"
        if not (tooling / "bin/uv").is_file():
            subprocess.run([sys.executable, "-m", "venv", tooling], check=True)
            subprocess.run(
                [tooling / "bin/python", "-m", "pip", "install", "uv==0.13.10"],
                check=True,
            )
        uv = str(tooling / "bin/uv")
    python = os.getenv("DESK_PYTHON", "3.12")
    if group in ("all", "python"):
        subprocess.run(
            [uv, "sync", "--locked", "--python", python],
            cwd=Path(__file__).resolve().parents[1],
            check=True,
        )
        for name in (*LOCKED, *PIP):
            cwd = ROOT / name

            def run(args):
                subprocess.run([uv, *args], cwd=cwd, check=True)

            if name in LOCKED:
                run(["sync", "--locked", "--no-dev", "--python", python])
            else:
                if not (cwd / ".venv/bin/python").exists():
                    run(["venv", "--python", python])
                if (cwd / "requirements.lock").exists():
                    run(["pip", "install", "-r", "requirements.lock"])
                else:
                    run(
                        [
                            "pip",
                            "install",
                            "setuptools==84.2.1",
                            "wheel==0.45.1",
                            "duckdb==1.5.6",
                        ]
                    )
                run(["pip", "install", "--no-build-isolation", "--no-deps", "-e", "."])
    if group in ("all", "native"):
        for name in RUST:
            subprocess.run(
                ["cargo", "build", "--release", "--locked"], cwd=ROOT / name, check=True
            )
        for name in NATIVE:
            subprocess.run(
                [
                    "cmake",
                    "-S",
                    ".",
                    "-B",
                    "build",
                    "-DCMAKE_BUILD_TYPE=Release",
                    "-DBUILD_TESTING=OFF",
                ],
                cwd=ROOT / name,
                check=True,
            )
            subprocess.run(
                ["cmake", "--build", "build", "--parallel", "3"],
                cwd=ROOT / name,
                check=True,
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "group", choices=["python", "native", "all"], default="all", nargs="?"
    )
    build(parser.parse_args().group)
