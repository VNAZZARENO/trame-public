"""P11-23 — matrice validée de visibilité de la barre fx (Calcul ON / OFF), données synthétiques (scène de PATCH 1).

Calcul ON : barre visible en permanence. Calcul OFF : barre visible UNIQUEMENT pendant la saisie / modification d'une formule
(« = » ou F2 sur une formule), masquée après Entrée / Échap ; jamais pour une simple sélection (même d'une cellule à formule).
"""
from __future__ import annotations

import os

from playwright.sync_api import expect

from test_patch1_barre_formule import (  # noqa: F401
    FOCUS_CELLULE, c, calc, cellule, clic_objet, clic_vide, editeur, enregistrer, etat, fx, masquee, noeud, projet, scene,
    selectionnes, trame, visible)

PREUVES = os.environ.get("TRAME_P1123_PREUVES")
SUFFIXE = os.environ.get("TRAME_P1123_SUFFIXE", "apres")


def capture(page, nom):
    if PREUVES:
        os.makedirs(PREUVES, exist_ok=True)
        page.screenshot(path=os.path.join(PREUVES, f"{nom}_{SUFFIXE}.png"))


def test_matrice_calcul_off_selections_masquees(scene):
    """Calcul OFF : aucune sélection (objet, tableau, cellule, cellule à formule, slide 2) n'affiche la barre."""
    page, pid = scene()
    calc(page, False)
    avant = projet(page, pid)
    masquee(page, "aucun objet")
    for eid in ("g0", "s0", "i0", "x0"):
        clic_objet(page, eid); masquee(page, "objet " + eid)
    cellule(page, 2, 2).click(); masquee(page, "cellule classique (OFF)")
    capture(page, "off_cellule_classique")
    page.locator(".dm-workspace-thumb").nth(1).click(); masquee(page, "changement de slide")
    page.locator(".dm-workspace-thumb").nth(0).click(); masquee(page, "retour slide 1")
    assert projet(page, pid) == avant


def test_calcul_on_barre_permanente(scene):
    """Calcul ON : visible sans sélection, sur chaque type d'objet, sur une cellule, après changement de slide ; espace rendu en OFF."""
    page, pid = scene()
    calc(page, False); off = masquee(page, "OFF sans sélection")
    calc(page, True); on = visible(page, "ON sans sélection")
    assert abs(off["canvas"]["h"] - (on["canvas"]["h"] + on["barH"])) <= 1, (off, on)   # hauteur entière rendue en OFF
    capture(page, "on_sans_selection")
    for eid in ("g0", "s0", "i0", "x0"):
        clic_objet(page, eid); visible(page, "ON objet " + eid)
    cellule(page, 1, 2).click(); visible(page, "ON cellule", "B1"); expect(fx(page)).to_have_value("5")
    clic_vide(page); visible(page, "ON zone vide")
    page.keyboard.press("PageDown"); visible(page, "ON slide 2")
    page.keyboard.press("PageUp"); visible(page, "ON retour")


def test_off_formule_cellule_egal_f2_entree_echap_et_resultats(scene):
    """Calcul OFF : « = » dans la cellule affiche la barre (focus et caractères conservés) ; Entrée la masque ; une cellule à
    formule sélectionnée reste masquée ; F2 sur la formule l'affiche ; Échap la masque sans écrire ; texte ordinaire : masquée."""
    page, pid = scene()
    calc(page, False)
    avant = projet(page, pid)
    cellule(page, 1, 3).click(); masquee(page, "cellule C1")
    page.keyboard.type("=A2+A3")                                           # saisie directe, sans pause
    assert page.evaluate(FOCUS_CELLULE, ["r1", "c3"]), "focus perdu à l'apparition de la barre"
    expect(editeur(page, 1, 3)).to_have_text("=A2+A3"); expect(fx(page)).to_have_value("=A2+A3")
    visible(page, "OFF saisie « = »")
    capture(page, "off_saisie_formule")
    page.keyboard.press("Enter")
    expect(cellule(page, 1, 3)).to_have_text("50"); masquee(page, "OFF après Entrée")
    cellule(page, 1, 3).click(); masquee(page, "OFF cellule à formule sélectionnée")
    page.keyboard.press("F2"); visible(page, "OFF F2 sur une formule")
    expect(fx(page)).to_have_value("=A2+A3")
    page.keyboard.type("*2"); expect(fx(page)).to_have_value("=A2+A3*2")
    page.keyboard.press("Escape")
    expect(cellule(page, 1, 3)).to_have_text("50"); masquee(page, "OFF après Échap")
    cellule(page, 2, 3).click(); page.keyboard.type("texte"); masquee(page, "OFF texte ordinaire en cellule")
    expect(editeur(page, 2, 3)).to_have_text("texte")
    page.keyboard.press("Escape"); expect(cellule(page, 2, 3)).to_have_text("2")
    cellule(page, 3, 3).click(); page.keyboard.type("=SOMME(A1:A3)"); visible(page, "OFF fonction SOMME")
    page.keyboard.press("Enter"); expect(cellule(page, 3, 3)).to_have_text("60"); masquee(page, "OFF après SOMME")
    cellule(page, 2, 3).click(); page.keyboard.type("=SOMME(A1:B1)*(C1-A3)"); page.keyboard.press("Enter")   # imbriquée
    expect(cellule(page, 2, 3)).to_have_text("300"); masquee(page, "OFF après formule imbriquée")
    p = enregistrer(page, pid)
    assert c(p, 1, 3)["formula"]["expr"] == "=A2+A3" and c(p, 1, 3)["value"] == 50
    assert c(p, 3, 3)["formula"]["expr"] == "=SOMME(A1:A3)" and c(p, 3, 3)["value"] == 60
    assert c(p, 2, 3)["formula"]["expr"] == "=SOMME(A1:B1)*(C1-A3)" and c(p, 2, 3)["value"] == 300
    for r, k in ((1, 1), (2, 1), (3, 1), (1, 2), (2, 2), (3, 2)):
        assert c(p, r, k) == c(avant, r, k), ("cellule source modifiée", r, k)
    page.reload(); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='t0']"); masquee(page, "F5 (OFF par défaut)")
    expect(cellule(page, 2, 3)).to_have_text("300")


def test_bascule_calcul_pendant_edition_et_undo(scene):
    """Désactiver Calcul pendant une saisie de formule : barre conservée jusqu'à Entrée ; activer pendant : visible après.
    Undo / Redo sans réapparition en OFF ; mode sombre."""
    page, pid = scene(sombre=True)
    calc(page, True)
    cellule(page, 1, 3).click(); visible(page, "ON cellule")
    fx(page).click(); fx(page).fill("=A1+B1")                               # brouillon dans la barre
    page.locator("[data-ref=btnCalc]").click()                              # Calcul OFF pendant l'édition
    expect(page.locator("[data-ref=btnCalc]")).to_have_attribute("aria-checked", "false")
    visible(page, "OFF pendant la saisie dans la barre"); expect(fx(page)).to_have_value("=A1+B1")   # brouillon conservé
    capture(page, "sombre_bascule_pendant_edition")
    fx(page).click(); page.keyboard.press("End"); page.keyboard.press("Enter")
    expect(cellule(page, 1, 3)).to_have_text("15"); masquee(page, "OFF après validation")
    cellule(page, 2, 3).click(); page.keyboard.type("=A2")                   # saisie en cellule, Calcul OFF
    visible(page, "OFF saisie en cellule")
    page.locator("[data-ref=btnCalc]").click()                              # Calcul ON pendant l'édition
    expect(page.locator("[data-ref=btnCalc]")).to_have_attribute("aria-checked", "true")
    visible(page, "ON après activation pendant l'édition")
    calc(page, False); clic_vide(page); masquee(page, "OFF zone vide")
    page.keyboard.press("Control+z"); masquee(page, "Undo en OFF")
    page.keyboard.press("Control+y"); masquee(page, "Redo en OFF")
    expect(cellule(page, 1, 3)).to_have_text("15")
