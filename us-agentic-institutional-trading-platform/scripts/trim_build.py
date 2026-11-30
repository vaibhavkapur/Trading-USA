"""Discard intermediates only in the image build stage."""

from pathlib import Path
import shutil
import tempfile


def main():
    root = Path("/app")
    if Path(__file__).resolve().parents[2] != root:
        raise SystemExit("This script only runs while building the /app image")
    for path in root.glob("*/target"):
        with tempfile.TemporaryDirectory() as tmp:
            binaries = [
                p
                for p in (path / "release").glob("*")
                if p.is_file() and "." not in p.name
            ]
            for binary in binaries:
                shutil.move(binary, Path(tmp) / binary.name)
            shutil.rmtree(path)
            (path / "release").mkdir(parents=True)
            for p in Path(tmp).iterdir():
                shutil.move(p, path / "release" / p.name)
    for deps in root.glob("*/build/_deps"):
        shutil.rmtree(deps)


if __name__ == "__main__":
    main()
