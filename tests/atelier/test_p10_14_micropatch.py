"""P10-14 micro-patch — D1 (propriétés historiques d'un thème jamais perdues), D2 (bordures : seule la propriété modifiée évolue), D3 (toutes les tailles de
police autorisées enregistrables) et preuve D4 (véritables formules, liaisons DataLoader et graphiques inchangés par l'éditeur). Vrai dialogue, vrai endpoint
/api/themes, objets JSON comparés."""
import copy
import json
import os
from pathlib import Path

import pytest
from playwright.sync_api import expect

from banc_final_phase4 import final_scene  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import elements_de_test, td
from test_calc_mode import calc
from test_p10_14_themes_tableaux import ouvrir, th, cell, champ, glisser, choisir, aretes, stylec, selection

HIST = {"id": "historique", "name": "Historique", "zebra": True, "headerBackground": "#123456", "headerColor": "#FFFFFF", "bodyBackground": "#DDEEFF",
        "bodyBandBackground": "#CCCCCC", "bodyColor": "#028282", "fontSizePt": 12}
SANS_TAILLE = {"id": "sans-taille", "name": "Sans taille", "zebra": True, "headerBackground": "#111111", "headerColor": "#EEEEEE", "bodyBackground": "#FAFAFA",
               "bodyBandBackground": "#E0E0E0", "bodyColor": "#222222"}
AUTRE = {"id": "autre", "name": "Autre thème", "zebra": False, "headerBackground": "#000000", "headerColor": "#FFFFFF", "bodyBackground": "#FFFFFF",
         "bodyBandBackground": "#F0F0F0", "bodyColor": "#101828", "fontSizePt": 10}
CELLS = [{} for _ in range(30)]
CELLS[3] = {"background": "#1D4274", "color": "#FFFFFF", "bold": True, "fontSizePt": 3, "align": "center", "fontFamily": "Arial",
            "borders": {"top": {"widthPt": 1.5, "dash": "dashed", "color": "#D05B5B"}}}
AVEC_CELLS = {"id": "avec-cells", "name": "Avec styles", "zebra": True, "headerBackground": "#222222", "headerColor": "#DDDDDD", "bodyBackground": "#FFFFFF",
              "bodyBandBackground": "#EEEEEE", "bodyColor": "#000000", "fontSizePt": 11, "cells": CELLS}


def preuve(nom, objet):
    if os.environ.get("TRAME_P10_PREUVES"):
        d = Path(os.environ["TRAME_P10_PREUVES"]) / "themes"
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{nom}.json").write_text(json.dumps(objet, ensure_ascii=False, indent=1), encoding="utf-8")


def catalogue(p):
    return p.evaluate("fetch('api/themes').then(r => r.json())")


def poser(s, themes):
    p = s.page
    c = catalogue(p)
    c["themes"] = copy.deepcopy(themes)
    assert p.request.put(s.url + "/api/themes", data={"catalog": c, "base": c["revision"]}).status == 200


def ouvrir_theme(s, nom):
    d = ouvrir(s)
    d.locator(f'[data-dm-th=lib-item][title="{nom}"]').click()   # P10-16 : panneau Mes thèmes
    return d


def enregistrer(d):
    th(d, "save").click()
    expect(th(d, "status")).to_contain_text("Modèle enregistré")


def themes(p):
    return catalogue(p)["themes"]


# ------------------------------------------------------------------------------------------------------------------------------------ D1
def test_d1_proprietes_historiques_conservees(final_scene):  # noqa: F811
    s, p = final_scene, final_scene.page
    s.create(elements_de_test())
    depart = [AUTRE, HIST, SANS_TAILLE, AVEC_CELLS]
    poser(s, depart)
    p.reload(); td(p, "r1", "c1").wait_for()
    # 1. ouverture + enregistrement SANS modification, pour chacun des thèmes : propriétés, ordre et autres thèmes strictement identiques
    for t in (HIST, SANS_TAILLE, AVEC_CELLS):
        d = ouvrir_theme(s, t["name"])
        enregistrer(d)
        th(d, "close").click()
        assert themes(p) == depart, t["name"]
    assert "cells" not in next(x for x in themes(p) if x["id"] == "historique")             # jamais de champ cells ajouté à un ancien thème
    assert "fontSizePt" not in next(x for x in themes(p) if x["id"] == "sans-taille")       # ni de taille générale inventée
    preuve("D1_historique_apres_sauvegarde_sans_modification", next(x for x in themes(p) if x["id"] == "historique"))
    # 2. changement de nom seul
    d = ouvrir_theme(s, "Historique")
    th(d, "name").fill("Historique renommé")
    enregistrer(d)
    th(d, "close").click()
    attendu = [AUTRE, dict(HIST, name="Historique renommé"), SANS_TAILLE, AVEC_CELLS]
    assert themes(p) == attendu
    # 3. modification d'une seule cellule : seule cells[14].color apparaît, tout l'historique est conservé
    d = ouvrir_theme(s, "Historique renommé")
    cell(d, 14).click(); champ(d, "tcolor-hex", "#C00000")
    enregistrer(d)
    th(d, "close").click()
    t = next(x for x in themes(p) if x["id"] == "historique")
    assert {k: v for k, v in t.items() if k != "cells"} == dict(HIST, name="Historique renommé")      # zebra, en-tête, bande, taille : intacts
    assert t["cells"][14] == {"color": "#C00000"} and all(c == {} for i, c in enumerate(t["cells"]) if i != 14)
    assert [x for x in themes(p) if x["id"] != "historique"] == [AUTRE, SANS_TAILLE, AVEC_CELLS]    # autres thèmes et ordre
    assert [x["id"] for x in themes(p)] == ["autre", "historique", "sans-taille", "avec-cells"]
    preuve("D1_historique_apres_modification_d_une_cellule", t)
    # 4. F5 puis nouvelle sauvegarde sans modification : identique
    avant = themes(p)
    p.reload(); td(p, "r1", "c1").wait_for()
    d = ouvrir_theme(s, "Historique renommé")
    assert stylec(d, 14)["color"] == "rgb(192, 0, 0)" and stylec(d, 13)["color"] == "rgb(2, 130, 130)"   # la base historique reste l'aperçu des autres cellules
    enregistrer(d)
    assert themes(p) == avant
    # 5. thème possédant déjà des styles individuels : conservés et modifiables
    d.locator('[data-dm-th=lib-item][title="Avec styles"]').click()
    assert stylec(d, 3)["font"] == "Arial" and stylec(d, 3)["size"] == "4px" and stylec(d, 3)["weight"] == "700"
    cell(d, 5).click(); th(d, "bold").click()
    enregistrer(d)
    t = next(x for x in themes(p) if x["id"] == "avec-cells")
    assert t["cells"][3] == CELLS[3] and t["cells"][5] == {"bold": True} and {k: v for k, v in t.items() if k != "cells"} == {k: v for k, v in AVEC_CELLS.items() if k != "cells"}


# ------------------------------------------------------------------------------------------------------------------------------------ D2
def test_d2_bordures_styles_mixtes_modification_ciblee(final_scene):  # noqa: F811
    s, p = final_scene, final_scene.page
    s.create(elements_de_test())
    d = ouvrir(s)
    cell(d, 14).click(); th(d, "side-top").click(); champ(d, "bcolor-hex", "#D05B5B")                 # A : rouge, continu, 1 pt
    cell(d, 15).click(); th(d, "side-top").click(); champ(d, "bcolor-hex", "#2F6FD0"); th(d, "bdash").select_option("dashed")   # B : bleu, tirets, 1 pt
    px = lambda pt: pt * 96 / 72  # noqa: E731
    A, B = aretes(d, 14)["top"], aretes(d, 15)["top"]
    assert (A["color"], A["style"]) == ("rgb(208, 91, 91)", "solid") and (B["color"], B["style"]) == ("rgb(47, 111, 208)", "dashed")
    choisir(d, [14, 15])                                                                               # sélection seule : rien ne change, contrôles « Mixte »
    assert aretes(d, 14)["top"] == A and aretes(d, 15)["top"] == B
    assert th(d, "bdash").input_value() == "" and th(d, "bcolor-hex").input_value() == "" and th(d, "bwidth").input_value() == "1"
    # épaisseur seule : couleurs et traits différents conservés
    th(d, "bwidth").select_option("1.5")
    A, B = aretes(d, 14)["top"], aretes(d, 15)["top"]
    assert (A["color"], A["style"]) == ("rgb(208, 91, 91)", "solid") and (B["color"], B["style"]) == ("rgb(47, 111, 208)", "dashed")
    assert abs(A["w"] - px(1.5)) < 0.3 and abs(B["w"] - px(1.5)) < 0.3
    # couleur seule avec épaisseurs différentes
    cell(d, 15).click(); th(d, "bwidth").select_option("3")
    choisir(d, [14, 15]); assert th(d, "bwidth").input_value() == ""
    champ(d, "bcolor-hex", "#1F9A87")
    A, B = aretes(d, 14)["top"], aretes(d, 15)["top"]
    assert A["color"] == B["color"] == "rgb(31, 154, 135)" and abs(A["w"] - px(1.5)) < 0.3 and abs(B["w"] - px(3)) < 0.3 and (A["style"], B["style"]) == ("solid", "dashed")
    # type de trait seul avec couleurs différentes
    cell(d, 14).click(); champ(d, "bcolor-hex", "#D05B5B"); choisir(d, [14, 15])
    th(d, "bdash").select_option("dotted")
    A, B = aretes(d, 14)["top"], aretes(d, 15)["top"]
    assert A["style"] == B["style"] == "dotted" and A["color"] == "rgb(208, 91, 91)" and B["color"] == "rgb(31, 154, 135)"
    assert abs(A["w"] - px(1.5)) < 0.3 and abs(B["w"] - px(3)) < 0.3
    # plusieurs côtés différents d'une même cellule
    cell(d, 14).click(); th(d, "side-left").click(); champ(d, "bcolor-hex", "#2F6FD0")                # tous les côtés posés prennent la couleur
    th(d, "bwidth").select_option("0.5")
    cell(d, 14).click()
    ar = aretes(d, 14)
    assert set(ar) == {"top", "left"} and ar["top"]["color"] == ar["left"]["color"] == "rgb(47, 111, 208)"
    # côtés aux styles différents : épaisseur seule les conserve
    cell(d, 14).click(); th(d, "side-top").click(); th(d, "side-top").click()                            # retire puis repose le haut avec le style courant
    champ(d, "bcolor-hex", "#D05B5B"); cell(d, 14).click()
    assert aretes(d, 14)["top"]["color"] == aretes(d, 14)["left"]["color"] == "rgb(208, 91, 91)"
    # cellule sans bordure : jamais créée par une modification d'apparence ; frontière partagée avec voisine non sélectionnée : seul le côté commun change
    choisir(d, [14, 20])                                                                                # 20 : aucune bordure ; 8 = voisine du haut de 14, non sélectionnée
    th(d, "bwidth").select_option("2.25")
    assert aretes(d, 20) == {} and set(aretes(d, 8)) == {"bottom"} and abs(aretes(d, 8)["bottom"]["w"] - px(2.25)) < 0.3
    assert aretes(d, 8)["bottom"] == aretes(d, 14)["top"]                                               # même définition des deux côtés
    assert set(aretes(d, 13)) == {"right"} and abs(aretes(d, 13)["right"]["w"] - px(2.25)) < 0.3         # voisine de gauche : côté commun seulement
    assert stylec(d, 8)["bg"] == stylec(d, 9)["bg"] and stylec(d, 8)["color"] == stylec(d, 9)["color"]    # texte et fond des voisines intacts
    # frontière partagée entre deux cellules sélectionnées, sélection non contiguë et rectangulaire
    th(d, "b-none").click(); glisser(d, 7, 15); th(d, "b-all").click()
    glisser(d, 7, 15); champ(d, "bcolor-hex", "#1F9A87"); th(d, "bdash").select_option("dashed")
    for i in (7, 8, 9, 13, 14, 15):
        assert all(v["color"] == "rgb(31, 154, 135)" and v["style"] == "dashed" for v in aretes(d, i).values()), i
    assert aretes(d, 8)["bottom"] == aretes(d, 14)["top"] and aretes(d, 13)["right"] == aretes(d, 14)["left"]
    th(d, "b-none").click(); choisir(d, [0, 29]); th(d, "b-outer").click(); champ(d, "bcolor-hex", "#96174B")
    assert all(v["color"] == "rgb(150, 23, 75)" for i in (0, 29) for v in aretes(d, i).values()) and aretes(d, 28) and aretes(d, 28)["right"]["color"] == "rgb(150, 23, 75)"
    # sauvegarde et rechargement : propriétés JSON et styles dessinés
    th(d, "name").fill("Bordures mixtes"); enregistrer(d)
    t = next(x for x in themes(p) if x["name"] == "Bordures mixtes")
    preuve("D2_theme_bordures_apres_modifications_ciblees", t)
    th(d, "close").click(); p.reload(); td(p, "r1", "c1").wait_for()
    d = ouvrir_theme(s, "Bordures mixtes")
    assert aretes(d, 0)["top"]["color"] == "rgb(150, 23, 75)" and aretes(d, 28)["right"]["color"] == "rgb(150, 23, 75)" and aretes(d, 8) == {} and aretes(d, 20) == {}
    s.capture("P10-14_D2_bordures_mixtes_apres_rechargement")


# ------------------------------------------------------------------------------------------------------------------------------------ D3
@pytest.mark.parametrize("taille", [2, 3, 4, 200])
def test_d3_tailles_individuelles_enregistrables(final_scene, taille):  # noqa: F811
    s, p = final_scene, final_scene.page
    s.create(elements_de_test())
    d = ouvrir(s)
    th(d, "select-all").click(); champ(d, "size", str(taille))
    th(d, "name").fill(f"Taille {taille}"); enregistrer(d)
    t = next(x for x in themes(p) if x["name"] == f"Taille {taille}")
    assert all(c["fontSizePt"] == taille for c in t["cells"])
    assert ("fontSizePt" in t) == (taille >= 1) and (taille < 1 or t["fontSizePt"] == taille)      # taille générale : seulement si elle respecte son contrat (1 à 4 000, P11-16)
    preuve(f"D3_theme_taille_{taille}", t)
    th(d, "close").click(); p.reload(); td(p, "r1", "c1").wait_for()
    d = ouvrir_theme(s, f"Taille {taille}")
    assert th(d, "size").input_value() == str(taille)
    assert all(abs(float(stylec(d, i)["size"][:-2]) - taille * 96 / 72) < 0.01 for i in (0, 29))


def test_d3_tailles_mixtes_et_entrees_invalides(final_scene):  # noqa: F811
    s, p = final_scene, final_scene.page
    s.create(elements_de_test())
    d = ouvrir(s)
    cell(d, 0).click(); champ(d, "size", "2"); cell(d, 1).click(); champ(d, "size", "4"); cell(d, 29).click(); champ(d, "size", "200")   # 200 pt en dernier : son texte déborde sur les voisines
    th(d, "name").fill("Tailles mixtes"); enregistrer(d)
    t = next(x for x in themes(p) if x["name"] == "Tailles mixtes")
    assert [t["cells"][i].get("fontSizePt") for i in (0, 1, 2, 29)] == [2, 4, None, 200] and "fontSizePt" not in t
    for refuse in ("0", "4001", "0.5"):                                                                  # refus explicite, rien n'est écrit
        cell(d, 5).click(); champ(d, "size", refuse)
        expect(th(d, "status")).to_contain_text("Taille attendue de 1 à 4000")
        assert stylec(d, 5)["size"] == "14.6667px"


def test_d3_parite_validation_js_serveur(final_scene):  # noqa: F811
    s, p = final_scene, final_scene.page
    s.create(elements_de_test())
    cat = catalogue(p)
    for valeur, valide in ((1, True), (1.9, True), (4, True), (4000, True), (0.9, False), (4001, False), (0, False), ("12", False), ("a", False), (None, True), (True, False)):
        cellules = [dict(c) for c in CELLS]
        cellules[0] = {"fontSizePt": valeur}
        theme = dict(AVEC_CELLS, cells=cellules)
        c = dict(cat, themes=[theme])
        js = p.evaluate("(c) => DeckMaker.workspace.colorPalette.validCatalog(c)", c)
        statut = p.request.put(s.url + "/api/themes", data={"catalog": c, "base": cat["revision"]}).status
        assert js is valide and (statut == 200) is valide, (valeur, js, statut)
        if valide:
            cat = catalogue(p)
    # taille générale historique : contrat 1 à 4 000 (P11-16 ; avant 4 à 200)
    for valeur, valide in ((1, True), (4000, True), (0.5, False), (4001, False)):
        c = dict(cat, themes=[dict(HIST, fontSizePt=valeur)])
        js = p.evaluate("(c) => DeckMaker.workspace.colorPalette.validCatalog(c)", c)
        statut = p.request.put(s.url + "/api/themes", data={"catalog": c, "base": cat["revision"]}).status
        assert js is valide and (statut == 200) is valide, (valeur, js, statut)
        if valide:
            cat = catalogue(p)


# ------------------------------------------------------------------------------------------------------------------------------------ D4
def test_d4_formules_liaisons_et_graphiques_inchanges(final_scene):  # noqa: F811
    s, p = final_scene, final_scene.page
    e = elements_de_test()[0]
    e["style"]["columnStyles"]["c2"]["format"] = {"kind": "number", "decimals": 2, "currency": None}
    e["style"]["columnStyles"]["c3"]["format"] = {"kind": "percent", "decimals": 1, "currency": None}
    pid = s.create([e] + elements_de_test()[1:])
    calc(p, True)
    # vraie formule du mode Calcul : « = » puis clics sur deux cellules (une liée au DataLoader synthétique), puis formule référençant la première
    td(p, "r3", "c2").click(); p.keyboard.press("=")
    td(p, "r1", "c2").click(); p.keyboard.type("+"); td(p, "r2", "c2").click(); p.keyboard.press("Enter")
    td(p, "r3", "c3").click(); p.keyboard.press("=")
    td(p, "r3", "c2").click(); p.keyboard.type("*"); td(p, "r2", "c2").click(); p.keyboard.press("Enter")
    s.save()
    avant = s.project(pid)
    ligne3 = next(r for r in s.element(pid)["content"]["rows"] if r["rowKey"] == "r3")["cells"]
    assert ligne3["c2"]["formula"]["expr"].startswith("=") and ligne3["c3"]["formula"]["expr"].startswith("=")      # vraies formules, pas du texte
    assert abs(ligne3["c2"]["value"] - (4.2 + 1.1)) < 1e-9 and abs(ligne3["c3"]["value"] - (4.2 + 1.1) * 1.1) < 1e-9
    assert ligne3["c3"]["formula"]["expr"] != ligne3["c2"]["formula"]["expr"] and any(b["seriesId"] for b in s.element(pid)["bindings"])   # référence entre cellules ; liaison DataLoader
    preuve("D4_modele_avant", {"formules": {k: v["formula"] for k, v in ligne3.items() if v.get("formula")}, "valeurs": {k: v["value"] for k, v in ligne3.items()}})
    annuler_avant = p.get_by_role("button", name="Annuler").first.is_disabled()
    d = ouvrir(s)
    th(d, "select-all").click(); champ(d, "bg-hex", "#1D4274"); champ(d, "tcolor-hex", "#FFFFFF"); th(d, "bold").click(); th(d, "b-outer").click()
    cell(d, 14).click(); champ(d, "bg-hex", "#EDA100"); th(d, "side-top").click()
    th(d, "name").fill("Thème formules"); enregistrer(d)
    th(d, "close").click()
    assert p.get_by_role("button", name="Annuler").first.is_disabled() == annuler_avant                  # historique de la présentation non modifié par l'éditeur
    apres = s.project(pid)
    assert apres == avant                                                                                # modèle complet, révision comprise
    p.reload(); td(p, "r1", "c1").wait_for()
    recharge = s.project(pid)
    assert recharge["slides"] == avant["slides"] and recharge["trame"] == avant["trame"]
    ligne3b = next(r for r in s.element(pid)["content"]["rows"] if r["rowKey"] == "r3")["cells"]
    assert ligne3b == ligne3 and ligne3b["c2"]["formula"] == ligne3["c2"]["formula"]
    assert td(p, "r3", "c2").inner_text().strip() not in ("", "#VALEUR!") and next(x for x in themes(p) if x["name"] == "Thème formules")
    preuve("D4_modele_apres", {"formules": {k: v["formula"] for k, v in ligne3b.items() if v.get("formula")}, "valeurs": {k: v["value"] for k, v in ligne3b.items()}})
