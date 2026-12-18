"""Base 100 (style.rebase) — copies rebasées de chart-render.js et validation de contrats.js, exécutées par Node (aucun navigateur).
Voir tests/base100_graphiques.js ; parité Python : tests/export_pptx/test_base100_export.py."""
import subprocess
import sys
from pathlib import Path

import playwright

RACINE = Path(__file__).resolve().parents[2]


def test_base100_rendu_et_contrat():
    node = Path(playwright.__file__).parent / "driver" / ("node.exe" if sys.platform == "win32" else "node")
    r = subprocess.run([str(node), str(RACINE / "tests" / "base100_graphiques.js"), RACINE.as_posix()], capture_output=True, text=True, timeout=120, encoding="utf-8")
    assert r.returncode == 0 and "TOUT PASSE" in r.stdout, r.stdout + r.stderr
