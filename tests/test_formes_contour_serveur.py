"""T05.23 — contour d'une forme côté serveur : style.strokeDash (solid | dashed | dotted) et style.strokeOpacity (0 à 1).

Clés facultatives (absent ou null = continu, opaque) : mêmes refus que contrats.js (parité : tests/contrat_poc2/
test_formes_contour_contrat.py, mêmes valeurs). Enregistrement réel par l'API (TestClient, dossier temporaire).
"""
import copy
import json
import math
from pathlib import Path

import pytest

from test_trame import client, reglages  # noqa: F401 — serveur Trame de test sur un dossier temporaire
from trame import poc2, projets

FIXTURES = Path(__file__).parent / "contrat_poc2" / "fixtures"
POC2 = json.loads((FIXTURES / "poc2_complet.json").read_text(encoding="utf-8"))
POC1 = json.loads((FIXTURES / "poc1_complet.json").read_text(encoding="utf-8"))

# mêmes listes que le test navigateur (parité)
TIRETS_VALIDES = ["solid", "dashed", "dotted", None]
TIRETS_INVALIDES = ["Dashed", "double", "", "dash", 1, True, ["dashed"], {"dash": "dashed"}]
OPACITES_VALIDES = [0, 0.25, 0.5, 1, 1.0, None]
OPACITES_INVALIDES = [-0.01, 1.01, 2, "0.5", True, False, [0.5]]


def forme(projet):
    return next(e for d in projet["slides"] for e in d["elements"] if e["elementId"] == "el-p2-forme")


def avec_style(**cles):
    projet = copy.deepcopy(POC2)
    forme(projet)["style"].update(cles)
    return projet


@pytest.mark.parametrize("tirets", TIRETS_VALIDES)
def test_style_du_trait_accepte(tirets):
    assert projets.erreurs(avec_style(strokeDash=tirets)) == []


@pytest.mark.parametrize("tirets", TIRETS_INVALIDES)
def test_style_du_trait_invalide_refuse_avec_un_message_situe(tirets):
    erreurs = projets.erreurs(avec_style(strokeDash=tirets))
    assert len(erreurs) == 1 and "el-p2-forme" in erreurs[0] and "style.strokeDash" in erreurs[0], erreurs


@pytest.mark.parametrize("opacite", OPACITES_VALIDES)
def test_transparence_du_contour_acceptee(opacite):
    assert projets.erreurs(avec_style(strokeOpacity=opacite)) == []


@pytest.mark.parametrize("opacite", OPACITES_INVALIDES)
def test_transparence_du_contour_invalide_refusee(opacite):
    erreurs = projets.erreurs(avec_style(strokeOpacity=opacite))
    assert len(erreurs) == 1 and "style.strokeOpacity" in erreurs[0], erreurs


@pytest.mark.parametrize("valeur", [math.nan, math.inf, -math.inf])
def test_nombre_non_fini_refuse(valeur):
    assert any("non fini" in e for e in projets.erreurs(avec_style(strokeOpacity=valeur)))


def test_les_deux_cles_sont_independantes_de_fill_opacity():
    projet = avec_style(strokeDash="dotted", strokeOpacity=0.4)
    assert forme(projet)["style"]["fillOpacity"] == 0.8 and projets.erreurs(projet) == []
    assert projets.erreurs(avec_style(strokeOpacity=0.4, fillOpacity=0.2)) == []


def test_cles_reservees_aux_formes_inchangees_ailleurs():
    """Les autres types ne sont pas concernés : leurs règles restent celles du contrat v1.3 (aucun refus ajouté)."""
    projet = copy.deepcopy(POC2)
    for d in projet["slides"]:
        for e in d["elements"]:
            if e["kind"] == "image":
                e["style"]["strokeDash"] = "dashed"
    assert projets.erreurs(projet) == projets.erreurs(POC2) == []


def test_anciens_projets_sans_les_cles_toujours_valides_et_non_modifies():
    assert projets.erreurs(POC2) == []
    migre, rapport = poc2.migrer(copy.deepcopy(POC1))
    assert projets.erreurs(migre) == []
    formes = [e for d in migre["slides"] for e in d["elements"] if e["kind"] == "shape"]
    assert formes and all("strokeDash" not in e["style"] and "strokeOpacity" not in e["style"] for e in formes)
    assert not any(c["path"].endswith(("strokeDash", "strokeOpacity")) for c in rapport["changes"] if c.get("path"))


def test_migration_poc1_conserve_les_cles_de_contour():
    poc1 = copy.deepcopy(POC1)
    e = next(e for d in poc1["slides"] for e in d["elements"] if e["kind"] == "shape")
    e["style"].update(strokeDash="dashed", strokeOpacity=0.5)
    migre, _ = poc2.migrer(poc1)
    m = next(x for d in migre["slides"] for x in d["elements"] if x["elementId"] == e["elementId"])
    assert (m["style"]["strokeDash"], m["style"]["strokeOpacity"]) == ("dashed", 0.5)


# -- enregistrement réel par l'API -------------------------------------------------------------------------------------

def _creer(client):  # noqa: F811
    projet_id = client.post("/api/projets", json={"nom": "Formes"}).json()["projectId"]
    return projet_id, {**copy.deepcopy(POC2), "projectId": projet_id}


def test_enregistrement_et_relecture_sans_perte(client):  # noqa: F811
    projet_id, projet = _creer(client)
    forme(projet)["style"].update(stroke="#24528F", strokeWidthPt=2, strokeDash="dashed", strokeOpacity=0.5)
    reponse = client.put(f"/api/projets/{projet_id}", json={"projet": projet, "base": 0})
    assert reponse.status_code == 200, reponse.text
    relu = forme(client.get(f"/api/projets/{projet_id}").json())
    assert relu["style"] == {"fill": "#dce6f5", "stroke": "#24528F", "strokeWidthPt": 2, "fillOpacity": 0.8,
                             "strokeDash": "dashed", "strokeOpacity": 0.5}
    assert relu["layout"] == forme(projet)["layout"] and relu["content"] == forme(projet)["content"]


@pytest.mark.parametrize("cles", [{"strokeDash": "double"}, {"strokeOpacity": 1.5}, {"strokeOpacity": "0.5"}])
def test_enregistrement_invalide_refuse_422_sans_toucher_au_fichier(client, reglages, cles):  # noqa: F811
    projet_id, projet = _creer(client)
    assert client.put(f"/api/projets/{projet_id}", json={"projet": projet, "base": 0}).status_code == 200
    fichier = reglages.projets / f"{projet_id}.json"
    avant = fichier.read_bytes()
    forme(projet)["style"].update(cles)
    reponse = client.put(f"/api/projets/{projet_id}", json={"projet": projet, "base": 1})
    assert reponse.status_code == 422 and "style.stroke" in reponse.json()["detail"], reponse.text
    assert fichier.read_bytes() == avant
