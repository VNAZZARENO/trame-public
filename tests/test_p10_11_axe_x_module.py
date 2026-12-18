"""P10-11 : module axis-x.js (fonctions pures) exécuté sans navigateur (Node de Playwright), oracle calendaire indépendant."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_p9_12_excel_modele import NODE, RACINE, _lancer, pytestmark  # noqa: E402,F401


def test_module_axe_x():
    code, sortie = _lancer(RACINE / "tests" / "p10_11_axis_x.js", RACINE)
    print(sortie)
    assert code == 0 and "TOUT OK" in sortie, sortie
