"""Contrat poc-2 v1.4 (T05.28) — parité navigateur / serveur des nouvelles propriétés : sections, slides masquées,
dispositions (fixtures_v14/structure_v14.json, générées par generer_structure_v14.py, données synthétiques).

Chaque cas invalide doit être refusé par contrats.js (validateProject) ET par le serveur (projets.erreurs), avec le
même fragment de message. La base, un projet v1.3 sans aucune nouvelle propriété et les variantes permises sont acceptés
des deux côtés. Duplication de projet (navigateur et serveur) : sections et décor à nouvelles identités, toujours valides.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from conftest import fixture
from trame import projets

V14 = json.loads((Path(__file__).resolve().parent / "fixtures_v14" / "structure_v14.json").read_text(encoding="utf-8"))
BASE = V14["base"]


def appliquer(base, operations):
    p = copy.deepcopy(base)
    for op in operations:
        chemin, cible = op[1], p
        for cle in chemin[:-1]:
            cible = cible[cle]
        if op[0] == "set":
            cible[chemin[-1]] = op[2]
        else:
            del cible[chemin[-1]]
    return p


def navigateur(page, projet):
    return page.evaluate("p => DeckMaker.utils.validateProject(p)", projet)


def test_fixtures_generees_a_jour():
    import generer_structure_v14 as g
    assert V14["base"] == json.loads(json.dumps(g.BASE)) and V14["cas"] == json.loads(json.dumps(g.CAS))


def test_base_valide_des_deux_cotes(contrat):
    assert navigateur(contrat, BASE) == {"ok": True, "errors": []}
    assert projets.erreurs(copy.deepcopy(BASE)) == []


@pytest.mark.parametrize("variante", [
    ("projet v1.3 sans nouvelle propriété", lambda p: [p.pop(k) for k in ("sections", "layouts")] and
     [[s.pop(k, None) for k in ("hidden", "layoutId")] + [[e.pop(k, None) for k in ("placeholderKey", "decor", "slideNumber")] for e in s["elements"]]
      for s in p["slides"]]),
    ("sections vides", lambda p: p.__setitem__("sections", [])),
    ("dispositions vides et slides sans disposition", lambda p: [p.__setitem__("layouts", [])] and
     [[s.pop("layoutId", None)] + [[e.pop(k, None) for k in ("placeholderKey",)] for e in s["elements"]] for s in p["slides"]]),
    ("toutes les slides masquées", lambda p: [s.__setitem__("hidden", True) for s in p["slides"]]),
    ("une seule section", lambda p: p.__setitem__("sections", p["sections"][:1])),
    ("index d'emplacement 4294967295 (PowerPoint)", lambda p: [p["layouts"][0]["placeholders"][1].__setitem__("placeholderKey", "body-4294967295"),
                                                            p["slides"][1]["elements"][0].__setitem__("placeholderKey", "body-4294967295")]),
    ("nom de section de 120 caractères avec espace insécable", lambda p: p["sections"][0].__setitem__("name", "é " + "x" * 118)),
], ids=lambda v: v[0])
def test_variantes_permises(contrat, variante):
    p = copy.deepcopy(BASE)
    variante[1](p)
    assert navigateur(contrat, p) == {"ok": True, "errors": []}
    assert projets.erreurs(p) == []


def test_ancien_projet_poc2_complet_toujours_valide(contrat):
    ancien = fixture("poc2_complet.json")
    assert not any(k in ancien for k in ("sections", "layouts"))
    assert navigateur(contrat, ancien)["ok"] and projets.erreurs(copy.deepcopy(ancien)) == []


@pytest.mark.parametrize("cas", V14["cas"], ids=[c["regle"] + " " + c["nom"] for c in V14["cas"]])
def test_cas_refuse_des_deux_cotes(contrat, cas):
    p = appliquer(BASE, cas["operations"])
    v = navigateur(contrat, p)
    serveur = projets.erreurs(copy.deepcopy(p))
    assert not v["ok"] and any(cas["fragment"] in e for e in v["errors"]), v["errors"]
    assert serveur and any(cas["fragment"] in e for e in serveur), serveur


def test_duplication_navigateur_et_serveur(contrat):
    copie_js = contrat.evaluate("p => DeckMaker.utils.duplicateProject(p)", BASE)
    copie_py = projets.copie(copy.deepcopy(BASE))
    for c in (copie_js, copie_py):
        assert navigateur(contrat, c) == {"ok": True, "errors": []} and projets.erreurs(copy.deepcopy(c)) == []
        assert [s["sectionId"] for s in c["sections"]] != ["sec-a", "sec-b"]
        ordre = [s["slideId"] for s in c["slides"]]
        assert [ordre.index(s["startSlideId"]) for s in c["sections"]] == [0, 2]
        assert c["layouts"][0]["decor"][0]["elementId"] != "el-decor-modele"
        assert [s.get("layoutId") for s in c["slides"]] == ["lay-titre", "lay-titre", None, "lay-vierge"]
        assert [s.get("hidden") for s in c["slides"]] == [None, True, None, False]
