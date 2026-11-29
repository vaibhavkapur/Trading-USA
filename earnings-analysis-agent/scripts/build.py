"""Build a relocatable Python zipapp with matching, inspectable fixture files."""

import shutil
import zipapp
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
target = ROOT / "build"
target.mkdir(exist_ok=True)
zipapp.create_archive(
    ROOT / "src",
    target=target / "earnings.pyz",
    main="earnings.cli:run",
    interpreter="/usr/bin/env python3",
    filter=lambda p: "__pycache__" not in p.parts and p.suffix != ".pyc",
)
shutil.copytree(ROOT / "fixtures", target / "fixtures", dirs_exist_ok=True)
print(target / "earnings.pyz")
