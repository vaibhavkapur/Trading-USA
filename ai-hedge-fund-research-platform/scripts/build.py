"""Build a standalone offline executable archive with the Python standard library."""

import zipapp
from pathlib import Path

root = Path(__file__).resolve().parents[1]
target = root / "dist" / "research-desk.pyz"
target.parent.mkdir(exist_ok=True)
zipapp.create_archive(
    root / "src",
    target,
    interpreter="/usr/bin/env python3",
    filter=lambda path: "__pycache__" not in path.parts and path.suffix != ".pyc",
)
print(target)
