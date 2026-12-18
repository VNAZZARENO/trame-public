"""Logique JS sans navigateur, via le Node déjà fourni par Playwright."""
import subprocess
import sys
from pathlib import Path

import playwright


def test_p11_27_logique_javascript():
    root = Path(__file__).resolve().parents[1]
    node = Path(playwright.__file__).parent / "driver" / ("node.exe" if sys.platform == "win32" else "node")
    result = subprocess.run([str(node), str(root / "tests/p11_27_catalogue.js"), str(root)], capture_output=True, encoding="utf-8", timeout=30)
    print(result.stdout)
    assert result.returncode == 0, result.stdout + result.stderr
