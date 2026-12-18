"""P7-20 — clôture : extensions ADDITIVES du contrat, mêmes acceptations et mêmes refus dans contrats.js et trame/poc2.py :
style.cellPaddingPt et cellStyles.*.*.paddingPt (marges { top, right, bottom, left } de 0 à 100 pt, quatre côtés requis),
style.verticalAlign (top, middle, bottom), format.auto (booléen : format déduit). Projets antérieurs sans ces clés :
inchangés et valides. Fixture synthétique poc2_complet."""
import copy
import json
from pathlib import Path

import pytest

from trame import projets

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "poc2_complet.json").read_text(encoding="utf-8"))
MARGES = {"top": 3.6, "right": 7.2, "bottom": 3.6, "left": 7.2}


def variante(modifier):
    p = copy.deepcopy(FIXTURE)
    modifier(next(x for s in p["slides"] for x in s["elements"] if x["elementId"] == "el-p2-tab")["style"])
    return p


def js_ok(page, projet):
    return page.evaluate("p => DeckMaker.utils.validateProject(p).ok", projet)


def test_projet_anterieur_sans_les_cles_valide(contrat):
    texte = json.dumps(FIXTURE)
    assert all(k not in texte for k in ("cellPaddingPt", "paddingPt", '"auto": true', '"auto": false'))
    assert projets.erreurs(FIXTURE) == [] and js_ok(contrat, FIXTURE) is True


ACCEPTES = {
    "marges du tableau": lambda st: st.update(cellPaddingPt=dict(MARGES)),
    "marges nulles": lambda st: st.update(cellPaddingPt={"top": 0, "right": 0, "bottom": 0, "left": 0}),
    "marges d'une cellule": lambda st: st["cellStyles"]["r1"]["c2"].update(paddingPt={"top": 1, "right": 2, "bottom": 3, "left": 4}),
    "ancrage du tableau": lambda st: st.update(verticalAlign="top"),
    "format déduit": lambda st: st["columnStyles"]["c2"]["format"].update(auto=True),
    "format choisi (auto false)": lambda st: st["columnStyles"]["c2"]["format"].update(auto=False),
    "format déduit d'une cellule": lambda st: st["cellStyles"]["r1"]["c2"].update(format={"kind": "number", "decimals": 3, "currency": None, "auto": True}),
}
REFUSES = {
    "côté manquant": lambda st: st.update(cellPaddingPt={"top": 1, "right": 1, "bottom": 1}),
    "côté inconnu": lambda st: st.update(cellPaddingPt={**MARGES, "middle": 1}),
    "marge négative": lambda st: st.update(cellPaddingPt={**MARGES, "top": -1}),
    "marge > 100 pt": lambda st: st.update(cellPaddingPt={**MARGES, "left": 101}),
    "marge texte": lambda st: st["cellStyles"]["r1"]["c2"].update(paddingPt={**MARGES, "top": "3"}),
    "ancrage inconnu": lambda st: st.update(verticalAlign="center"),
    # format de CELLULE : validé des deux côtés (columnStyles n'est validé que par contrats.js, asymétrie antérieure)
    "auto non booléen": lambda st: st["cellStyles"]["r1"]["c2"].update(format={"kind": "number", "decimals": 1, "currency": None, "auto": "oui"}),
}


@pytest.mark.parametrize("nom", list(ACCEPTES))
def test_cles_acceptees_des_deux_cotes(contrat, nom):
    p = variante(ACCEPTES[nom])
    assert projets.erreurs(p) == [] and js_ok(contrat, p) is True, nom


@pytest.mark.parametrize("nom", list(REFUSES))
def test_valeurs_refusees_des_deux_cotes(contrat, nom):
    p = variante(REFUSES[nom])
    assert projets.erreurs(p) and js_ok(contrat, p) is False, nom
