"""P11-04 PATCH V140 — chaînes littérales (D1), remplacement complet d'une formule (D2), F2 (vrai Workspace, vrai moteur).

Scène P11-04 avec B4 = 7 : A1:A3 = 10, 20, 30 ; B2..B9 = 2, 3, 7, 5, 6, 7, 8, 9 ; destinations en colonne C.
« | » des docstrings = curseur.
"""
from __future__ import annotations

import os

import pytest
from playwright.sync_api import expect

from test_p11_04_navigation import AC, CREER, VIDE, cel, fx, td  # noqa: F401
from test_patch1_barre_formule import calc, enregistrer, masquee, projet, trame  # noqa: F401

PREUVES = os.environ.get("TRAME_P1104P_PREUVES")
SUFFIXE = os.environ.get("TRAME_P1104P_SUFFIXE", "apres")
CREER_B4 = CREER.replace("[null, 4]", "[null, 7]")
assert CREER_B4 != CREER


@pytest.fixture
def scene_b4(navigateur, trame):
    ctxs, erreurs = [], []

    def ouvrir(sombre=False):
        ctx = navigateur.new_context(viewport={"width": 1600, "height": 1000}); ctxs.append(ctx)
        ctx.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
        if sombre:
            ctx.add_init_script("localStorage.setItem('trame-theme', 'dark')")
        page = ctx.new_page(); page.on("pageerror", lambda e: erreurs.append(str(e)))
        page.goto(trame + "/donnees"); page.wait_for_function("window.DeckMaker && DeckMaker.utils")
        pid = page.evaluate(CREER_B4)
        page.goto(trame + "/projets/" + pid); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='tk']")
        return page, pid

    yield ouvrir
    for c in ctxs:
        c.close()
    assert not erreurs, erreurs


def capture(page, nom):
    if PREUVES:
        os.makedirs(PREUVES, exist_ok=True)
        page.screenshot(path=os.path.join(PREUVES, f"{nom}_{SUFFIXE}.png"))


def caret_cellule(page, pos):
    page.evaluate("""p => { const ce = document.querySelector('.dm-workspace-slide [contenteditable]'), n = ce.firstChild, r = document.createRange();
      r.setStart(n, p); r.collapse(true); const s = getSelection(); s.removeAllRanges(); s.addRange(r); }""", pos)


def caret_barre(page, pos):
    page.evaluate("p => { const i = document.querySelector('.dm-fx__input'); i.focus(); i.setSelectionRange(p, p); }", pos)


def nav_reperes(page):
    return page.evaluate("() => document.querySelectorAll('.dm-workspace-slide td.dm-fx-ref--nav').length")


SOURCES = [(1, 1, 10), (2, 1, 20), (3, 1, 30), (2, 2, 2), (3, 2, 3), (4, 2, 7), (5, 2, 5), (9, 2, 9)]


def sources_intactes(p):
    for r, k, v in SOURCES:
        assert cel(p, r, k)["value"] == v and "formula" not in cel(p, r, k), ("source modifiée", r, k)


def test_d1_chaines_litterales_cellule_et_barre(scene_b4):
    """D1 : dans une chaîne "…", les flèches (et Maj + flèches) déplacent le curseur, n'insèrent jamais de référence."""
    page, pid = scene_b4()
    calc(page, False)
    formule = '=NB.SI(A1:A3;"<=10")'
    td(page, 4, 3).click(); page.keyboard.type(formule); page.keyboard.press("Escape") if page.locator(AC).is_visible() else None
    expect(td(page, 4, 3)).to_have_text(formule)
    caret_cellule(page, 15)                                                     # ="…;"<|=10"
    for k in ("ArrowLeft", "ArrowRight", "Shift+ArrowLeft", "Shift+ArrowRight", "ArrowUp", "ArrowDown"):
        page.keyboard.press(k); expect(td(page, 4, 3)).to_have_text(formule)
    assert nav_reperes(page) == 0
    capture(page, "d1_cellule_chaine_intacte")
    page.keyboard.press("End"); page.keyboard.press("Enter"); expect(td(page, 4, 3)).to_have_text("1")   # =NB.SI(…"<=10") = 1
    # barre fx (Calcul ON) : guillemets doublés, référence apparente dans la chaîne, imbrication ; navigation après la chaîne
    calc(page, True)
    td(page, 5, 3).click(); fx(page).click()
    for texte, pos in (('=SI(A1>5;"a""<b";"c")', 14), ('=NB.SI(A1:A3;"=A1")', 15), ('=SOMME(A1;NB.SI(A2:A3;"<=20"))', 24)):
        fx(page).fill(texte); caret_barre(page, pos)
        for k in ("ArrowLeft", "ArrowRight", "Shift+ArrowLeft"):
            page.keyboard.press(k); expect(fx(page)).to_have_value(texte)
    fx(page).fill('=NB.SI(A1:A3;"<=20")+'); caret_barre(page, len('=NB.SI(A1:A3;"<=20")+'))
    page.keyboard.press("ArrowLeft"); expect(fx(page)).to_have_value('=NB.SI(A1:A3;"<=20")+B5')   # après la chaîne : pointage normal
    page.keyboard.press("Enter"); expect(td(page, 5, 3)).to_have_text("7")                      # 2 + B5 (5)
    p = enregistrer(page, pid)
    assert cel(p, 4, 3)["formula"]["expr"] == formule and cel(p, 4, 3)["value"] == 1
    assert cel(p, 5, 3)["formula"]["expr"] == '=NB.SI(A1:A3;"<=20")+B5' and cel(p, 5, 3)["value"] == 7
    sources_intactes(p)


def test_d2_remplacement_complet_cellule_et_barre_echap_validation_f5(scene_b4):
    """D2 : formule existante (=A1+A2) remplacée en tapant « = » (cellule) ou en vidant la barre : pointage ; Échap restaure,
    Entrée enregistre =B4 ; F2 et double-clic : édition ; Undo/Redo ; F5."""
    page, pid = scene_b4()
    calc(page, False)
    td(page, 4, 3).click(); page.keyboard.type("=A1+A2"); page.keyboard.press("Enter"); expect(td(page, 4, 3)).to_have_text("30")
    # cellule : frappe directe de « = » sur une formule existante → pointage
    td(page, 4, 3).click(); page.keyboard.type("="); page.keyboard.press("ArrowLeft")
    expect(td(page, 4, 3)).to_have_text("=B4"); capture(page, "d2_cellule_remplacement_pointage")
    page.keyboard.press("Escape"); expect(td(page, 4, 3)).to_have_text("30")                  # annulation : formule d'origine
    # F2 sur la formule existante → édition (flèches = curseur), F2 → pointage, F2 → édition
    page.keyboard.press("F2"); page.keyboard.press("ArrowLeft"); expect(td(page, 4, 3)).to_have_text("=A1+A2")
    page.keyboard.press("End"); page.keyboard.type("+"); page.keyboard.press("F2"); page.keyboard.press("ArrowLeft")
    expect(td(page, 4, 3)).to_have_text("=A1+A2+B4"); page.keyboard.press("F2"); page.keyboard.press("ArrowLeft")
    expect(td(page, 4, 3)).to_have_text("=A1+A2+B4"); page.keyboard.press("Escape"); expect(td(page, 4, 3)).to_have_text("30")
    # double-clic sur la formule existante → édition
    td(page, 4, 3).dblclick(); page.keyboard.press("ArrowLeft"); expect(td(page, 4, 3)).to_have_text("=A1+A2")
    page.keyboard.press("Escape"); expect(td(page, 4, 3)).to_have_text("30")
    # barre fx (Calcul ON) : focus sur la formule existante (édition), tout sélectionner puis « = » → pointage
    calc(page, True)
    td(page, 4, 3).click(); fx(page).click(); page.keyboard.press("ArrowLeft"); expect(fx(page)).to_have_value("=A1+A2")
    page.keyboard.press("Control+a"); page.keyboard.type("="); page.keyboard.press("ArrowLeft")
    expect(fx(page)).to_have_value("=B4"); page.keyboard.press("ArrowDown"); expect(fx(page)).to_have_value("=B5")
    page.keyboard.press("ArrowUp"); expect(fx(page)).to_have_value("=B4")
    capture(page, "d2_barre_remplacement_pointage")
    page.keyboard.press("Escape"); expect(td(page, 4, 3)).to_have_text("30"); expect(fx(page)).to_have_value("=A1+A2")
    # validation de la formule de remplacement
    calc(page, False)
    td(page, 4, 3).click(); page.keyboard.type("="); page.keyboard.press("ArrowLeft"); page.keyboard.press("Enter")
    expect(td(page, 4, 3)).to_have_text("7"); masquee(page, "Calcul OFF après validation")
    page.keyboard.press("Escape")
    page.keyboard.press("Control+z"); expect(td(page, 4, 3)).to_have_text("30")
    page.keyboard.press("Control+y"); expect(td(page, 4, 3)).to_have_text("7")
    p = enregistrer(page, pid)
    assert cel(p, 4, 3)["formula"]["expr"] == "=B4" and cel(p, 4, 3)["value"] == 7
    sources_intactes(p)
    page.reload(); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='tn']")
    expect(td(page, 4, 3)).to_have_text("7")


def test_f2_autocompletion_ouverte_et_texte_ordinaire(scene_b4):
    """F2 : bascule même menu d'autocomplétion ouvert (sans toucher au menu) ; texte ordinaire : F2 sans effet (historique)."""
    page, pid = scene_b4()
    calc(page, False)
    td(page, 6, 3).click(); page.keyboard.type("=SO"); expect(page.locator(AC)).to_be_visible()
    page.keyboard.press("F2"); expect(page.locator(AC)).to_be_visible(); expect(td(page, 6, 3)).to_have_text("=SO")
    page.keyboard.press("Enter"); expect(td(page, 6, 3)).to_have_text("=SOMME(")              # Entrée : insertion (P11-03)
    page.keyboard.press("ArrowLeft"); expect(td(page, 6, 3)).to_have_text("=SOMME(")           # mode édition : curseur
    page.keyboard.press("F2"); page.keyboard.press("End"); page.keyboard.press("ArrowLeft")
    expect(td(page, 6, 3)).to_have_text("=SOMME(B6"); page.keyboard.press("Escape")
    expect(td(page, 6, 3)).to_have_text(VIDE)
    td(page, 7, 3).click(); page.keyboard.type("abc"); page.keyboard.press("F2"); page.keyboard.press("ArrowLeft")
    page.keyboard.type("X"); expect(td(page, 7, 3)).to_have_text("abXc")                        # F2 : aucun effet, ← = curseur
    page.keyboard.press("Escape"); expect(td(page, 7, 3)).to_have_text(VIDE)
    # tableau verrouillé : toujours protégé (la cellule liée est couverte par test_p11_04_navigation)
    avant = projet(page, pid)
    td(page, 1, 1, "tl").click(); page.keyboard.type("="); page.keyboard.press("ArrowLeft"); page.keyboard.press("Enter")
    expect(td(page, 1, 1, "tl")).to_have_text("5"); page.keyboard.press("Escape")
    assert projet(page, pid) == avant
