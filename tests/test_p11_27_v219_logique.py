import subprocess
import sys
from pathlib import Path

import playwright


def test_v219_regroupement_selection_et_limites():
    root = Path(__file__).resolve().parents[1]
    node = Path(playwright.__file__).parent / "driver" / ("node.exe" if sys.platform == "win32" else "node")
    r = subprocess.run([str(node), str(root / "tests/p11_27_v219_series.js"), str(root)], capture_output=True, encoding="utf-8", timeout=30)
    print(r.stdout)
    assert r.returncode == 0, r.stdout + r.stderr
