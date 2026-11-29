import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class NotebookTest(unittest.TestCase):
    def test_research_cells(self):
        for path in sorted((ROOT / "notebooks").glob("*.ipynb")):
            with self.subTest(path=path.name):
                notebook = json.loads(path.read_text())
                code = "\n".join(
                    "".join(cell["source"])
                    for cell in notebook["cells"]
                    if cell["cell_type"] == "code"
                )
                proc = subprocess.run(
                    [sys.executable, "-c", code],
                    cwd=path.parent,
                    text=True,
                    capture_output=True,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertIn("synthetic", proc.stdout)
