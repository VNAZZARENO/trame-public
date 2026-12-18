"""Contrat poc-2 v1.4 (T05.6) côté serveur : espacement des caractères, ombre et orientation du texte.

Propriétés facultatives : `run.style.letterSpacingPt` (−10 à 50 pt), `run.style.shadow` (booléen),
`style.textDirection` d'une zone de texte (horizontal | rotate90 | rotate270 | stacked). Absentes ou null = comportement
antérieur. Le style de zone d'un texte voit ses clés CONNUES contrôlées ; une clé inconnue y reste tolérée (décision
documentée : aucun projet existant ne doit devenir inenregistrable). Données synthétiques (fixtures du contrat).
"""
import copy
import json
import math
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from config import Settings
from trame import donnees, projets
from trame_api import creer_app

FIXTURES = Path(__file__).resolve().parent / "contrat_poc2" / "fixtures"
POC2 = json.loads((FIXTURES / "poc2_complet.json").read_text(encoding="utf-8"))


def _modifie(eid, fn):
    p = copy.deepcopy(POC2)
    for s in p["slides"]:
        for e in s["elements"]:
            if e["elementId"] == eid:
                fn(e)
    return p


def _run(i):
    def poser(cle, valeur):
        def fn(e):
            if valeur is _ABSENT:
                e["content"]["paragraphs"][0]["runs"][i]["style"].pop(cle, None)
            else:
                e["content"]["paragraphs"][0]["runs"][i]["style"][cle] = valeur
        return fn
    return poser


_ABSENT = object()


def _zone(cle, valeur):
    def fn(e):
        if valeur is _ABSENT:
            e["style"].pop(cle, None)
        else:
            e["style"][cle] = valeur
    return fn


def test_fixture_complete_v14_valide():
    assert projets.erreurs(POC2) == []
    vertical = next(e for s in POC2["slides"] for e in s["elements"] if e["elementId"] == "el-p2-vertical")
    assert vertical["style"]["textDirection"] == "rotate90"


@pytest.mark.parametrize("valeur", [-10, -1.5, 0, 0.01, 2.5, 50, None, _ABSENT])
def test_espacement_des_caracteres_accepte(valeur):
    assert projets.erreurs(_modifie("el-p2-vertical", _run(1)("letterSpacingPt", valeur))) == []


@pytest.mark.parametrize("valeur", [-10.01, -11, 50.5, 100, "2", True, [], {"pt": 2}])
def test_espacement_des_caracteres_refuse(valeur):
    erreurs = projets.erreurs(_modifie("el-p2-vertical", _run(1)("letterSpacingPt", valeur)))
    assert any("letterSpacingPt" in m and "espacement des caractères" in m for m in erreurs), erreurs


def test_espacement_non_fini_refuse():
    erreurs = projets.erreurs(_modifie("el-p2-vertical", _run(1)("letterSpacingPt", math.inf)))
    assert erreurs


@pytest.mark.parametrize("valeur", [True, False, None, _ABSENT])
def test_ombre_acceptee(valeur):
    assert projets.erreurs(_modifie("el-p2-vertical", _run(0)("shadow", valeur))) == []


@pytest.mark.parametrize("valeur", ["true", 1, 0, {"blurPt": 3}])
def test_ombre_refusee(valeur):
    erreurs = projets.erreurs(_modifie("el-p2-vertical", _run(0)("shadow", valeur)))
    assert any("shadow" in m and "booléen attendu" in m for m in erreurs), erreurs


@pytest.mark.parametrize("valeur", ["horizontal", "rotate90", "rotate270", "stacked", None, _ABSENT])
def test_orientation_acceptee(valeur):
    assert projets.erreurs(_modifie("el-p2-simple", _zone("textDirection", valeur))) == []


@pytest.mark.parametrize("valeur", ["vertical", "vert", "Rotate90", "", 90, True])
def test_orientation_refusee(valeur):
    erreurs = projets.erreurs(_modifie("el-p2-simple", _zone("textDirection", valeur)))
    assert any("style.textDirection" in m for m in erreurs), erreurs


@pytest.mark.parametrize("cle,valeur", [("align", "middle"), ("verticalAlign", "center"), ("fontSizePt", 4001),
                                        ("bold", "true"), ("italic", 1), ("fontFamily", "Arial}")])
def test_style_de_zone_valeurs_connues_controlees(cle, valeur):
    erreurs = projets.erreurs(_modifie("el-p2-simple", _zone(cle, valeur)))
    assert any(f"style.{cle}" in m for m in erreurs), erreurs


def test_style_de_zone_cle_inconnue_toleree_mais_passage_ferme():
    """Décision v1.4 : une clé de zone inconnue n'est pas refusée (comme avant) ; une clé de passage inconnue l'est toujours."""
    assert projets.erreurs(_modifie("el-p2-simple", _zone("autofit", True))) == []
    erreurs = projets.erreurs(_modifie("el-p2-vertical", _run(0)("textDirection", "rotate90")))
    assert any("clé inconnue « textDirection »" in m for m in erreurs), erreurs


def test_orientation_reservee_aux_textes():
    """textDirection n'existe que sur une zone de texte : sur une forme, la clé est une clé de style comme une autre (non lue)."""
    p = _modifie("el-p2-forme", _zone("textDirection", "vertical"))
    assert projets.erreurs(p) == []


# --- Vrai point d'enregistrement (PUT /api/projets/{id}) ----------------------------------------------------------

@pytest.fixture
def client(tmp_path):
    donnees.vider_cache()
    return TestClient(creer_app(Settings(data_dir=tmp_path)))


def _zone_v14():
    paras = [{"runs": [{"text": "Titre ", "style": {"shadow": True, "bold": True}},
                       {"text": "espacé", "style": {"letterSpacingPt": 2.5}}], "level": 0, "list": None},
             {"runs": [{"text": "Point", "style": {}}], "level": 1, "list": {"type": "bullet"}}]
    return {"elementId": "el-v14", "kind": "text", "name": "Vertical", "description": None,
            "layout": {"x": 0.1, "y": 0.1, "width": 0.2, "height": 0.6, "rotation": 30}, "locked": False,
            "detection": {"detected": True, "origin": "user-inserted"}, "bindings": [],
            "content": {"paragraphs": paras, "text": "Titre espacé\nPoint"},
            "style": {"fontFamily": "Calibri", "fontSizePt": 18, "bold": False, "italic": False, "underline": False,
                      "color": "#101828", "align": "left", "verticalAlign": "top", "background": None, "textDirection": "rotate270"}}


def _nouveau(client):
    cree = client.post("/api/projets", json={"nom": "T05.6", "auteur": "Agent 2"}).json()
    return client.get(f"/api/projets/{cree['projectId']}").json()


def test_enregistrement_http_v14_conserve_les_trois_proprietes(client):
    projet = _nouveau(client)
    projet["slides"][0]["elements"].append(_zone_v14())
    r = client.put(f"/api/projets/{projet['projectId']}", json={"projet": projet, "auteur": "Agent 2", "base": projet["trame"]["revision"]})
    assert r.status_code == 200, r.text
    relu = client.get(f"/api/projets/{projet['projectId']}").json()
    el = relu["slides"][0]["elements"][-1]
    assert el == _zone_v14()                                   # rien n'est réécrit : style, passages, géométrie, rotation


@pytest.mark.parametrize("chemin,valeur,fragment", [
    (("content", "paragraphs", 0, "runs", 1, "style", "letterSpacingPt"), 60, "letterSpacingPt"),
    (("content", "paragraphs", 0, "runs", 0, "style", "shadow"), "oui", "shadow"),
    (("style", "textDirection"), "vertical", "textDirection")])
def test_enregistrement_http_valeur_invalide_repond_422_sans_ecrire(client, chemin, valeur, fragment):
    projet = _nouveau(client)
    zone = _zone_v14()
    noeud = zone
    for k in chemin[:-1]:
        noeud = noeud[k]
    noeud[chemin[-1]] = valeur
    projet["slides"][0]["elements"].append(zone)
    r = client.put(f"/api/projets/{projet['projectId']}", json={"projet": projet, "auteur": "Agent 2", "base": projet["trame"]["revision"]})
    assert r.status_code == 422 and fragment in r.json()["detail"], (r.status_code, r.text)
    assert client.get(f"/api/projets/{projet['projectId']}").json()["slides"][0]["elements"] == []   # rien d'écrit


def test_enregistrement_http_projet_sans_proprietes_v14_inchange(client):
    """Compatibilité : un projet poc-2 sans les nouvelles clés s'enregistre et se relit à l'identique."""
    projet = _nouveau(client)
    zone = _zone_v14()
    zone["style"].pop("textDirection")
    for p in zone["content"]["paragraphs"]:
        for run in p["runs"]:
            run["style"].pop("letterSpacingPt", None)
            run["style"].pop("shadow", None)
    projet["slides"][0]["elements"].append(zone)
    r = client.put(f"/api/projets/{projet['projectId']}", json={"projet": projet, "auteur": "Agent 2", "base": projet["trame"]["revision"]})
    assert r.status_code == 200, r.text
    assert client.get(f"/api/projets/{projet['projectId']}").json()["slides"][0]["elements"][-1] == zone
