"""Format numérique par cellule (contrat v1.5 proposée) — validation serveur, parité avec contrats.js.

`style.cellStyles[r][c].format` facultatif, même schéma que `columnStyles[c].format` ({kind, decimals 0–6, currency ISO
ou null}, trois clés obligatoires) ; `null` = format de la colonne (convention § 6.3 des clés de CellStyle). Interdit
dans `headerCellStyles`. Mêmes listes que le test navigateur (test_formatage_individuel.py::test_8, parité).
Enregistrement réel par l'API (TestClient, dossier temporaire) : rien n'est écrit dans le vrai data/.
"""
import copy
import json
from pathlib import Path

import pytest

from test_trame import client, reglages  # noqa: F401 — serveur Trame de test sur un dossier temporaire
from trame import projets

POC2 = json.loads((Path(__file__).parent / "contrat_poc2" / "fixtures" / "poc2_complet.json").read_text(encoding="utf-8"))
VALIDES = [{"kind": "bps", "decimals": 0, "currency": None}, {"kind": "currency", "decimals": 2, "currency": "EUR"},
           {"kind": "percent", "decimals": 6, "currency": None}, None]
INVALIDES = [{"kind": "inconnu", "decimals": 0, "currency": None}, {"kind": "number", "decimals": 7, "currency": None},
             {"kind": "number", "decimals": 2}, {"kind": "currency", "decimals": 2, "currency": "eur"},
             {"kind": "number", "decimals": 2, "currency": None, "x": 1}, "percent"]


def tableau(p):
    return next(e for s in p["slides"] for e in s["elements"] if e["elementId"] == "el-p2-tab")


def avec_format(fmt, entete=False):
    p = copy.deepcopy(POC2)
    st = tableau(p)["style"]
    cible = st.setdefault("headerCellStyles", {}).setdefault("c3", {}) if entete else st["cellStyles"].setdefault("r3", {}).setdefault("c3", {})
    cible["format"] = fmt
    return p


def test_projet_existant_valide_et_fixture_porte_un_format_de_cellule():
    assert projets.erreurs(copy.deepcopy(POC2)) == []
    assert tableau(POC2)["style"]["cellStyles"]["r2"]["c3"]["format"] == {"kind": "bps", "decimals": 0, "currency": None}
    sans = copy.deepcopy(POC2)
    del tableau(sans)["style"]["cellStyles"]["r2"]
    assert projets.erreurs(sans) == [], "projet antérieur (sans format de cellule) : valide sans migration"


@pytest.mark.parametrize("fmt", VALIDES)
def test_format_de_cellule_valide_accepte(fmt):
    assert projets.erreurs(avec_format(fmt)) == []


@pytest.mark.parametrize("fmt", INVALIDES)
def test_format_de_cellule_invalide_refuse(fmt):
    assert projets.erreurs(avec_format(fmt))


@pytest.mark.parametrize("fmt", [VALIDES[0], None])
def test_format_refuse_sur_un_en_tete(fmt):
    assert any("format" in m for m in projets.erreurs(avec_format(fmt, entete=True)))


def test_api_enregistre_relit_et_refuse_en_422_sans_rien_ecrire(client):  # noqa: F811
    cree = client.post("/api/projets", json={"nom": "Format par cellule", "auteur": "Test"}).json()
    projet = client.get(f"/api/projets/{cree['projectId']}").json()
    tab = copy.deepcopy(tableau(POC2))
    projet["slides"][0]["elements"].append(tab)
    put = lambda p: client.put(f"/api/projets/{p['projectId']}", json={"projet": p, "auteur": "Test", "base": p["trame"]["revision"]})  # noqa: E731
    assert put(projet).status_code == 200
    relu = client.get(f"/api/projets/{projet['projectId']}").json()
    assert tableau(relu)["style"] == tab["style"] and tableau(relu)["content"] == tab["content"], "relu à l'identique"
    invalide = copy.deepcopy(relu)
    tableau(invalide)["style"]["cellStyles"]["r2"]["c3"]["format"]["decimals"] = 7
    reponse = put(invalide)
    assert reponse.status_code == 422 and "format" in reponse.json()["detail"]
    assert client.get(f"/api/projets/{projet['projectId']}").json() == relu, "rien n'est écrit"
