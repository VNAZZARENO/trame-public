"""P10-25 — modèle de période / fréquence des séries de graphique, exécuté par Node (aucun navigateur). Voir tests/p10_25_modele_graphiques.js."""
import subprocess
import sys
from pathlib import Path

import playwright

RACINE = Path(__file__).resolve().parents[2]


def test_p10_25_modele_periode_frequence():
    node = Path(playwright.__file__).parent / "driver" / ("node.exe" if sys.platform == "win32" else "node")
    r = subprocess.run([str(node), str(RACINE / "tests" / "p10_25_modele_graphiques.js"), RACINE.as_posix()], capture_output=True, text=True, timeout=120, encoding="utf-8")
    assert r.returncode == 0 and "TOUT PASSE" in r.stdout, r.stdout + r.stderr
