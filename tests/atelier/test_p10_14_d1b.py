"""P10-14 D1-B : une sauvegarde ne modifie que les propriétés effectivement éditées ; resynchronisation sur le thème enregistré. Vrai dialogue, vrai /api/themes."""
import copy
import json
import os
from pathlib import Path

from playwright.sync_api import expect

from banc_final_phase4 import final_scene  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import elements_de_test, td
from test_calc_mode import calc  # noqa: F401
from test_p10_14_themes_tableaux import th, cell, champ
from test_p10_14_micropatch import (HIST, AUTRE, poser, ouvrir_theme, ouvrir, enregistrer, themes, preuve)

UNI = {"background": "#0000FF", "color": "#FF0000", "fontSizePt": 18}
UNIFORME = {"id": "uniforme", "name": "Uniforme", "zebra": True, "headerBackground": "#111111", "headerColor": "#EEEEEE", "bodyBackground": "#FFFFFF",
            "bodyBandBackground": "#E0E0E0", "bodyColor": "#000000", "fontSizePt": 12, "cells": [dict(UNI) for _ in range(30)]}
VIDES = {"id": "vides", "name": "Vides", "zebra": False, "headerBackground": "#222222", "headerColor": "#DDDDDD", "bodyBackground": "#FAFAFA",
         "bodyBandBackground": "#EEEEEE", "bodyColor": "#101010", "fontSizePt": 11, "cells": [{} for _ in range(30)]}
CATALOGUE = [AUTRE, HIST, UNIFORME, VIDES]


def theme(p, i):
    return next(x for x in themes(p) if x["id"] == i)


def amorcer(s, extra=None):
    s.create(elements_de_test())
    poser(s, extra or CATALOGUE)
    s.page.reload(); td(s.page, "r1", "c1").wait_for()


def test_sauvegardes_successives_nouveau_theme(final_scene):  # noqa: F811
    s, p = final_scene, final_scene.page
    amorcer(s)
    for cle, hexa, saisie, champ_json, valeur in (("bg", "#223344", "#AABBCC", "bodyBackground", "#223344"),
                                                    ("tcolor", "#335577", "#EE1122", "bodyColor", "#335577")):
        d = ouvrir(s)
        th(d, "name").fill("Nouveau " + cle)
        th(d, "select-all").click(); champ(d, cle + "-hex", hexa)
        enregistrer(d)
        i = next(x for x in themes(p) if x["name"] == "Nouveau " + cle)
        premiere = copy.deepcopy(i)
        assert i[champ_json] == valeur and all(c.get("background" if cle == "bg" else "color") == hexa for c in i["cells"])
        cell(d, 7).click(); champ(d, cle + "-hex", saisie)   # sans fermer
        enregistrer(d)
        deuxieme = next(x for x in themes(p) if x["id"] == premiere["id"])
        assert deuxieme[champ_json] == valeur, "base précédente conservée"
        assert deuxieme["bodyBackground" if cle != "bg" else "bodyColor"] == premiere["bodyBackground" if cle != "bg" else "bodyColor"]
        attendu = copy.deepcopy(premiere); attendu["cells"][7]["background" if cle == "bg" else "color"] = saisie
        assert deuxieme == attendu
        enregistrer(d)   # troisième sans modification : identité stricte
        assert next(x for x in themes(p) if x["id"] == premiere["id"]) == deuxieme
        preuve("D1B_sauvegardes_successives_" + cle, {"premiere": premiere, "deuxieme": deuxieme})
        th(d, "close").click()
    # taille
    d = ouvrir(s)
    th(d, "name").fill("Nouveau taille"); th(d, "select-all").click(); champ(d, "size", "16"); enregistrer(d)
    premiere = next(x for x in themes(p) if x["name"] == "Nouveau taille"); assert premiere["fontSizePt"] == 16
    cell(d, 2).click(); champ(d, "size", "20"); enregistrer(d)
    deux = next(x for x in themes(p) if x["id"] == premiere["id"]); assert deux["fontSizePt"] == 16 and deux["cells"][2]["fontSizePt"] == 20
    enregistrer(d); assert next(x for x in themes(p) if x["id"] == premiere["id"]) == deux
    # F5 puis sauvegarde sans modification
    p.reload(); td(p, "r1", "c1").wait_for()
    avant = themes(p)
    d = ouvrir_theme(s, "Nouveau taille"); enregistrer(d); assert themes(p) == avant


def test_historiques_uniformes_cells_vides_edition_partielle(final_scene):  # noqa: F811
    s, p = final_scene, final_scene.page
    amorcer(s)
    for nom in ("Uniforme", "Vides", "Historique"):
        d = ouvrir_theme(s, nom); enregistrer(d); th(d, "close").click()
        assert themes(p) == CATALOGUE, nom
    assert theme(p, "vides")["cells"] == [{} for _ in range(30)] and "cells" not in theme(p, "historique")
    preuve("D1B_uniforme_apres_sauvegarde", theme(p, "uniforme")); preuve("D1B_30_styles_vides", theme(p, "vides"))
    # nom seul
    d = ouvrir_theme(s, "Uniforme"); th(d, "name").fill("Uniforme 2"); enregistrer(d)
    assert theme(p, "uniforme") == dict(UNIFORME, name="Uniforme 2")
    # bordure seule : base intacte
    th(d, "select-all").click(); th(d, "b-outer").click(); enregistrer(d)
    t = theme(p, "uniforme")
    assert {k: t[k] for k in ("bodyBackground", "bodyColor", "fontSizePt")} == {"bodyBackground": "#FFFFFF", "bodyColor": "#000000", "fontSizePt": 12} and t["cells"][0]["borders"]
    # fond seul : couleur et taille générales intactes
    th(d, "select-all").click(); champ(d, "bg-hex", "#123123"); enregistrer(d)
    t = theme(p, "uniforme")
    assert t["bodyBackground"] == "#123123" and t["bodyColor"] == "#000000" and t["fontSizePt"] == 12
    # chargement d'un autre thème : aucun héritage
    th(d, "select-all").click(); champ(d, "tcolor-hex", "#445566")   # modification non enregistrée
    d.locator('[data-dm-th=lib-item][title="Vides"]').click()   # P10-16 : panneau Mes thèmes
    p.get_by_role("alertdialog").get_by_role("button", name="Abandonner", exact=True).click()   # P10-16 : brouillon modifié -> décision explicite (abandon)
    enregistrer(d)
    assert theme(p, "vides") == VIDES and theme(p, "uniforme") == t
    # cells vides : une modification individuelle devient explicite, la propriété reste
    cell(d, 4).click(); th(d, "bold").click(); enregistrer(d)
    assert theme(p, "vides")["cells"][4] == {"bold": True} and theme(p, "vides")["bodyBackground"] == "#FAFAFA"
    th(d, "bold").click(); enregistrer(d)   # la propriété cells reste présente (30 objets)
    assert len(theme(p, "vides")["cells"]) == 30 and theme(p, "vides")["cells"][4] == {"bold": False}


def test_sauvegarde_refusee_puis_nouvelle_tentative(final_scene):  # noqa: F811
    s, p = final_scene, final_scene.page
    amorcer(s)
    d = ouvrir(s)
    th(d, "name").fill("Refus"); th(d, "select-all").click(); champ(d, "bg-hex", "#223344")
    etat = {"n": 0}
    def refuser(route):
        if route.request.method == "PUT" and etat["n"] == 0:
            etat["n"] += 1; route.fulfill(status=200, content_type="text/plain", body="réponse illisible (refus simulé)")
        else:
            route.continue_()
    p.route("**/api/themes", refuser)
    th(d, "save").click(); expect(th(d, "status")).not_to_contain_text("Enregistrement")
    assert not any(x["name"] == "Refus" for x in themes(p)) and etat["n"] == 1
    cell(d, 3).click(); champ(d, "bg-hex", "#AABBCC")        # modifications conservées, nouvelle tentative
    enregistrer(d)
    t = next(x for x in themes(p) if x["name"] == "Refus")
    assert t["bodyBackground"] == "#FFFFFF" and t["cells"][3]   # aucun enregistrement réussi : base initiale, sélection mixte = base non écrasée
    assert t["cells"][3]["background"] == "#AABBCC" and t["cells"][0]["background"] == "#223344"
    preuve("D1B_refus_puis_reussite", t)
