"""P11-03 — autocomplétion des fonctions (référence ergonomique Excel), vrai Workspace, vrai catalogue, données synthétiques.

Scène PATCH 1 : tableau t0, colonne A = 10, 20, 30 (A1:A3), B = 5, 4, 3, C = 1, 2, 3. Résultats calculés par le vrai moteur.
"""
from __future__ import annotations

import os

from playwright.sync_api import expect

from test_patch1_barre_formule import (  # noqa: F401
    FOCUS_CELLULE, c, calc, cellule, editeur, enregistrer, fx, masquee, projet, scene, trame, visible)

PREUVES = os.environ.get("TRAME_P1103_PREUVES")
SUFFIXE = os.environ.get("TRAME_P1103_SUFFIXE", "apres")
AC, DESC, TIP = ".dm-fx__ac", ".dm-fx__ac-desc", ".dm-fx__tip"


def capture(page, nom):
    if PREUVES:
        os.makedirs(PREUVES, exist_ok=True)
        page.screenshot(path=os.path.join(PREUVES, f"{nom}_{SUFFIXE}.png"))


def proposees(page):
    expect(page.locator(AC)).to_be_visible()
    return page.locator(f"{AC} .dm-fx__ac-item").evaluate_all("ns => ns.map(n => n.getAttribute('data-name'))")


def catalogue(page, prefixe):
    """Attendu = catalogue réel du moteur (DM.formulaFunctions.names), filtré par préfixe, dans son ordre."""
    return page.evaluate("p => DeckMaker.formulaFunctions.names.filter(n => n.startsWith(p))", prefixe)


def active(page):
    return page.locator(f"{AC} .dm-fx__ac-item--on").get_attribute("data-name")


def test_cellule_calcul_off_filtrage_clavier_insertion_echap(scene):
    page, pid = scene()
    calc(page, False)
    avant = projet(page, pid)
    cellule(page, 3, 3).click()
    page.keyboard.type("=so")                                                  # minuscules
    assert proposees(page) == catalogue(page, "SO") and len(catalogue(page, "SO")) >= 3, proposees(page)
    assert active(page) == "SOMME"
    expect(page.locator(DESC)).to_contain_text("SOMME(nombre ou plage;…)")
    expect(page.locator(DESC)).to_contain_text(page.evaluate("DeckMaker.formulaFunctions.descriptions.SOMME"))
    capture(page, "cellule_liste_et_infobulle")
    page.keyboard.type("mmep"); assert proposees(page) == ["SOMMEPROD"]        # filtrage à chaque caractère
    for _ in range(3):
        page.keyboard.press("Backspace")
    assert proposees(page) == catalogue(page, "SOM")                           # suppression : liste élargie
    page.keyboard.type("x"); expect(page.locator(AC)).to_be_hidden()          # préfixe sans résultat
    page.keyboard.press("Backspace"); assert proposees(page) == catalogue(page, "SOM")
    page.keyboard.press("ArrowDown"); assert active(page) == catalogue(page, "SOM")[1]
    expect(page.locator(DESC)).to_contain_text(catalogue(page, "SOM")[1])
    page.keyboard.press("ArrowUp"); assert active(page) == "SOMME"
    assert page.evaluate(FOCUS_CELLULE, ["r3", "c3"]), "focus perdu pendant la navigation"
    page.keyboard.press("Escape")                                              # ferme la liste, brouillon conservé
    expect(page.locator(AC)).to_be_hidden(); expect(editeur(page, 3, 3)).to_have_text("=som")
    assert page.evaluate(FOCUS_CELLULE, ["r3", "c3"])
    page.keyboard.type("m"); assert proposees(page) == catalogue(page, "SOMM")  # nouvelle frappe : liste rouverte
    page.keyboard.press("Enter")                                               # insère la proposition, ne valide pas
    expect(editeur(page, 3, 3)).to_have_text("=SOMME(")
    expect(page.locator(AC)).to_be_hidden()
    expect(page.locator(TIP)).to_be_visible(); expect(page.locator(TIP)).to_contain_text("SOMME")   # aide à la syntaxe
    capture(page, "cellule_aide_syntaxe_apres_insertion")
    visible(page, "Calcul OFF : saisie de formule en cours")
    assert page.evaluate(FOCUS_CELLULE, ["r3", "c3"])
    page.keyboard.type("A1:A3)"); page.keyboard.press("Enter")                 # validation finale normale
    expect(cellule(page, 3, 3)).to_have_text("60"); masquee(page, "Calcul OFF après validation")
    cellule(page, 2, 3).click(); page.keyboard.type("so"); expect(page.locator(AC)).to_be_hidden()   # texte ordinaire
    page.keyboard.press("Escape"); page.keyboard.press("Escape")
    expect(cellule(page, 2, 3)).to_have_text("2")
    p = enregistrer(page, pid)
    assert c(p, 3, 3)["formula"]["expr"] == "=SOMME(A1:A3)" and c(p, 3, 3)["value"] == 60
    for r, k in ((1, 1), (2, 1), (3, 1), (1, 2), (2, 2), (3, 2), (1, 3), (2, 3)):
        assert c(p, r, k) == c(avant, r, k), ("cellule modifiée", r, k)


def test_barre_fx_calcul_on_souris_milieu_parenthese_imbrication_references(scene):
    page, pid = scene()
    calc(page, True)
    cellule(page, 2, 3).click(); fx(page).click(); fx(page).fill("=1+SO")
    assert proposees(page) == catalogue(page, "SO")
    page.locator(f"{AC} .dm-fx__ac-item[data-name='SOMME']").hover()
    expect(page.locator(DESC)).to_contain_text("SOMME(nombre ou plage;…)")
    capture(page, "barre_fx_liste_survol")
    page.locator(f"{AC} .dm-fx__ac-item[data-name='SOMME']").click()          # sélection à la souris
    expect(fx(page)).to_have_value("=1+SOMME(")
    expect(fx(page)).to_be_focused()
    assert page.evaluate("() => document.querySelector('.dm-fx__input').selectionStart") == 9   # curseur après « ( »
    cellule(page, 1, 1).click()                                                 # Calcul ON : référence par clic
    expect(fx(page)).to_have_value("=1+SOMME(A1")
    fx(page).press("End"); page.keyboard.type(")"); page.keyboard.press("Enter")
    expect(cellule(page, 2, 3)).to_have_text("11")
    # insertion au milieu, parenthèse déjà présente : pas de seconde « ( », caractères suivants conservés
    cellule(page, 3, 2).click(); fx(page).click(); fx(page).fill("=SO(A1:A3)+5")
    fx(page).press("Home")
    for _ in range(3):
        fx(page).press("ArrowRight")
    assert proposees(page) == catalogue(page, "SO")
    page.keyboard.press("Tab")
    expect(fx(page)).to_have_value("=SOMME(A1:A3)+5")
    assert page.evaluate("() => document.querySelector('.dm-fx__input').selectionStart") == 7
    page.keyboard.press("Enter"); expect(cellule(page, 3, 2)).to_have_text("65")
    # fonction imbriquée (séparateur « ; » du moteur), hors de la plage A1:A3 (aucune référence circulaire)
    cellule(page, 3, 3).click(); fx(page).click(); fx(page).fill("=SOMME(A1;SO")
    assert proposees(page) == catalogue(page, "SO"); page.keyboard.press("Enter")
    expect(fx(page)).to_have_value("=SOMME(A1;SOMME(")
    page.keyboard.type("A2:A3))"); page.keyboard.press("Enter")
    # références, plage, chaîne littérale : aucune proposition abusive
    cellule(page, 1, 3).click(); fx(page).click()
    for texte in ("=A1", "=A1+B2:B", '="SO', "=$B", "=A1+B12"):
        fx(page).fill(texte); expect(page.locator(AC)).to_be_hidden()
    page.keyboard.press("Escape")
    p = enregistrer(page, pid)
    assert c(p, 2, 3)["formula"]["expr"] == "=1+SOMME(A1)" and c(p, 2, 3)["value"] == 11
    assert c(p, 3, 2)["formula"]["expr"] == "=SOMME(A1:A3)+5" and c(p, 3, 2)["value"] == 65
    assert c(p, 3, 3)["formula"]["expr"] == "=SOMME(A1;SOMME(A2:A3))" and c(p, 3, 3)["value"] == 60
    assert [c(p, r, 1)["value"] for r in (1, 2, 3)] == [10, 20, 30]
    assert c(p, 1, 3)["value"] == 1 and "formula" not in c(p, 1, 3)


def test_sombre_bascule_calcul_undo_redo_f5(scene):
    page, pid = scene(sombre=True)
    calc(page, False)
    cellule(page, 2, 3).click(); page.keyboard.type("=som")                     # sombre, en cellule
    assert proposees(page) == catalogue(page, "SOM")
    capture(page, "sombre_cellule_liste")
    page.keyboard.press("Escape"); page.keyboard.press("Escape")
    expect(cellule(page, 2, 3)).to_have_text("2")
    # bascule de Calcul pendant une saisie dans la barre (le clic sur le ruban termine une édition EN CELLULE : existant)
    calc(page, True)
    cellule(page, 1, 3).click(); fx(page).click(); fx(page).fill("=som")
    assert proposees(page) == catalogue(page, "SOM")
    page.locator("[data-ref=btnCalc]").click()                                  # Calcul OFF pendant la saisie
    expect(page.locator("[data-ref=btnCalc]")).to_have_attribute("aria-checked", "false")
    expect(fx(page)).to_have_value("=som"); visible(page, "Calcul OFF : formule en cours dans la barre")
    fx(page).click(); fx(page).press("End"); page.keyboard.type("m")
    assert proposees(page) == catalogue(page, "SOMM"); page.keyboard.press("Enter")
    expect(fx(page)).to_have_value("=SOMME(")
    capture(page, "sombre_barre_aide_syntaxe")
    page.keyboard.type("A1:A3)+5"); page.keyboard.press("Enter")
    expect(cellule(page, 1, 3)).to_have_text("65"); masquee(page, "Calcul OFF après validation")
    page.keyboard.press("Escape")
    page.keyboard.press("Control+z"); expect(cellule(page, 1, 3)).to_have_text("1")
    page.keyboard.press("Control+y"); expect(cellule(page, 1, 3)).to_have_text("65")
    p = enregistrer(page, pid)
    assert c(p, 1, 3)["formula"]["expr"] == "=SOMME(A1:A3)+5" and c(p, 1, 3)["value"] == 65
    page.reload(); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='t0']")
    expect(cellule(page, 1, 3)).to_have_text("65"); masquee(page, "F5 : Calcul OFF")
    expect(page.locator(AC)).to_be_hidden()
