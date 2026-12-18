"""P7-20 — clé HISTORIQUE CellStyle.wrap : depuis la décision (renvoi automatique, comportement natif PowerPoint),
elle ne commande plus l'affichage ; elle reste ACCEPTÉE pour que les projets enregistrés avec elle s'ouvrent et
s'enregistrent sans 422. Mêmes acceptations et mêmes refus dans contrats.js et trame/poc2.py (parité) ; projets antérieurs
sans la clé inchangés et valides. Fixture synthétique poc2_complet."""
import copy
import json
from pathlib import Path

import pytest

from trame import projets

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "poc2_complet.json").read_text(encoding="utf-8"))


def avec_wrap(valeur, entete=False):
    p = copy.deepcopy(FIXTURE)
    e = next(x for s in p["slides"] for x in s["elements"] if x["elementId"] == "el-p2-tab")
    e["style"]["cellStyles"]["r1"]["c2"]["wrap"] = valeur
    if entete:
        e["style"].setdefault("headerCellStyles", {}).setdefault("c1", {})["wrap"] = valeur
    return p


def js_ok(page, projet):
    return page.evaluate("p => DeckMaker.utils.validateProject(p).ok", projet)


def test_projet_sans_wrap_inchange_et_valide(contrat):
    assert "wrap" not in json.dumps(FIXTURE)
    assert projets.erreurs(FIXTURE) == [] and js_ok(contrat, FIXTURE) is True


@pytest.mark.parametrize("valeur", [True, False, None])
def test_wrap_booleen_accepte_partout(contrat, valeur):
    p = avec_wrap(valeur, entete=True)
    assert projets.erreurs(p) == [] and js_ok(contrat, p) is True


@pytest.mark.parametrize("valeur", ["oui", 1, 0, "true", [], {}])
def test_wrap_non_booleen_refuse_des_deux_cotes(contrat, valeur):
    p = avec_wrap(valeur)
    assert projets.erreurs(p) and js_ok(contrat, p) is False
