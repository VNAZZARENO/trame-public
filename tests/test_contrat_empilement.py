"""Graphiques empilés (T05.26, contrat v1.5 proposée) — validation serveur de `style.stacking`, parité avec contrats.js.

`stacked` ou `percent` ; absent ou null = non empilé ; seulement column, bar, area, sans type par série différent ni axe
secondaire. Mêmes cas que tests/atelier/test_graphiques_empiles.py (navigateur). Dossier de données temporaire.
"""
import copy
import json
from pathlib import Path

import pytest

from test_trame import client, reglages  # noqa: F401 — serveur Trame de test sur un dossier temporaire
from trame import projets

POC2 = json.loads((Path(__file__).parent / "contrat_poc2" / "fixtures" / "poc2_complet.json").read_text(encoding="utf-8"))


def graphique(p, eid="el-p2-combine"):
    return next(e for s in p["slides"] for e in s["elements"] if e["elementId"] == eid)


def simple(chart_type, stacking):
    """Le graphique combiné de la fixture, ramené à un seul type sur l'axe principal."""
    p = copy.deepcopy(POC2)
    g = graphique(p)
    g["content"]["chartType"] = chart_type
    for st in g["style"]["seriesStyles"].values():
        st.pop("chartType", None)
        st.pop("axis", None)
    g["style"]["stacking"] = stacking
    return p


@pytest.mark.parametrize("chart_type", ["column", "bar", "area"])
@pytest.mark.parametrize("stacking", ["stacked", "percent", None])
def test_empilement_valide(chart_type, stacking):
    assert projets.erreurs(simple(chart_type, stacking)) == []


@pytest.mark.parametrize("chart_type, stacking", [("line", "stacked"), ("column", "double"), ("column", 1), ("area", "")])
def test_empilement_invalide(chart_type, stacking):
    assert any("stacking" in m for m in projets.erreurs(simple(chart_type, stacking)))


def test_empilement_refuse_avec_type_par_serie_ou_axe_secondaire():
    p = copy.deepcopy(POC2)
    graphique(p)["style"]["stacking"] = "stacked"                       # la fixture a une courbe sur l'axe secondaire
    assert any("ni type par série ni axe secondaire" in m for m in projets.erreurs(p))


def test_api_enregistre_relit_et_refuse_en_422(client):  # noqa: F811
    cree = client.post("/api/projets", json={"nom": "Empilés", "auteur": "Test"}).json()
    projet = client.get(f"/api/projets/{cree['projectId']}").json()
    g = copy.deepcopy(graphique(simple("column", "percent")))
    projet["slides"][0]["elements"].append(g)
    put = lambda p: client.put(f"/api/projets/{p['projectId']}", json={"projet": p, "auteur": "Test", "base": p["trame"]["revision"]})  # noqa: E731
    assert put(projet).status_code == 200
    relu = client.get(f"/api/projets/{projet['projectId']}").json()
    assert graphique(relu)["style"]["stacking"] == "percent" and graphique(relu)["content"] == g["content"], "valeurs relues à l'identique"
    invalide = copy.deepcopy(relu)
    graphique(invalide)["content"]["chartType"] = "line"
    reponse = put(invalide)
    assert reponse.status_code == 422 and "stacking" in reponse.json()["detail"]
    assert client.get(f"/api/projets/{projet['projectId']}").json() == relu, "rien n'est écrit"
