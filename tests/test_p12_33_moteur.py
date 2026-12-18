"""P12-33 : moteur du mode Cadre fixe sous Node (tests/p12_33_cadre_fixe.js) et parité JavaScript / Python du contrat `fixedFrame`
(booléen facultatif, réservé aux tableaux ; absent = mode normal, projets antérieurs valides sans migration)."""
import json
import subprocess
from pathlib import Path

import pytest

from test_p9_12_excel_modele import NODE
from trame import projets

ICI = Path(__file__).resolve().parent


@pytest.mark.skipif(NODE is None, reason="Node de Playwright indisponible")
def test_moteur_et_contrat():
    base = (ICI / "contrat_poc2" / "fixtures" / "poc2_complet.json").read_bytes()
    r = subprocess.run([NODE, str(ICI / "p12_33_cadre_fixe.js")], input=base, capture_output=True, timeout=120)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")[-3000:]
    cas = json.loads(r.stdout)
    attendu = {"absent": 0, "vrai": 0, "faux": 0, "nul": 0, "texte": 1, "nombre": 1, "graphique": 1, "texte_faux": 0}
    assert {k: v["erreurs"] for k, v in cas.items()} == attendu
    assert {k: sum("fixedFrame" in e for e in projets.erreurs(v["projet"])) for k, v in cas.items()} == attendu
