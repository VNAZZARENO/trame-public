"""P11-04 — navigation clavier et sélection des références dans les formules (vrai Workspace, vrai moteur, données synthétiques).

Tableau « tn » (3 colonnes × 9 lignes, sans en-tête) : A1:A3 = 10, 20, 30 ; B2:B9 = 2..9 ; colonne C = destinations.
Tableau verrouillé « tl » ; tableau « tk » dont A1 est reliée (liaison synthétique).
"""
from __future__ import annotations

import os
import re

import pytest
from playwright.sync_api import expect

from test_patch1_barre_formule import calc, enregistrer, masquee, projet, trame, visible  # noqa: F401

PREUVES = os.environ.get("TRAME_P1104_PREUVES")
SUFFIXE = os.environ.get("TRAME_P1104_SUFFIXE", "apres")
AC = ".dm-fx__ac"
VIDE = re.compile(r"^(|Non renseigné)$")

CREER = """async () => {
  const U = DeckMaker.utils;
  const p = await (await fetch('api/projets', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ nom: 'P11-04 navigation (synthétique)', auteur: 'Test' }) })).json();
  const projet = await (await fetch('api/projets/' + p.projectId)).json();
  function tableau(id, layout, ncol, valeurs) {
    const e = U.createElement('table'); e.elementId = id; e.layout = layout;
    const proto = structuredClone(e.style.columnStyles.c1);
    e.content.columns = Array.from({ length: ncol }, (_, i) => ({ columnKey: 'c' + (i + 1), header: 'Col ' + (i + 1) }));
    e.content.rows = valeurs.map((v, r) => ({ rowKey: 'r' + (r + 1),
      cells: Object.fromEntries(e.content.columns.map((c, ci) => [c.columnKey, { value: v[ci] === undefined ? null : v[ci], bindingId: null }])) }));
    e.style.columnStyles = Object.fromEntries(e.content.columns.map(c => [c.columnKey, structuredClone(proto)]));
    e.bindings = [];
    return e;
  }
  const L = (x, y, w, h) => ({ x, y, width: w, height: h, rotation: 0 });
  const tn = tableau('tn', L(.04, .04, .5, .9), 3, [[10, null], [20, 2], [30, 3], [null, 4], [null, 5], [null, 6], [null, 7], [null, 8], [null, 9]]);
  const tl = tableau('tl', L(.6, .05, .3, .2), 2, [[5, 1], [6, 2]]); tl.locked = true;
  const tk = tableau('tk', L(.6, .5, .3, .2), 2, [[3, 1], [4, 2]]);
  tk.bindings = [{ bindingId: 'bk1', role: 'cell', seriesId: 'fixture_fonds|ZZF01 XX|NAV', universeId: 'fixture_fonds', label: 'ZZF01 XX · NAV', dateRule: { kind: 'report' } }];
  tk.content.rows[0].cells.c1.bindingId = 'bk1';
  projet.slides[0].elements = [tn, tl, tk];
  const r = await fetch('api/projets/' + p.projectId, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ projet, auteur: 'Test', base: projet.trame.revision }) });
  if (!r.ok) throw Error(await r.text());
  return p.projectId;
}"""


@pytest.fixture
def scene_n(navigateur, trame):
    ctxs, erreurs = [], []

    def ouvrir(sombre=False):
        ctx = navigateur.new_context(viewport={"width": 1600, "height": 1000}); ctxs.append(ctx)
        ctx.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
        if sombre:
            ctx.add_init_script("localStorage.setItem('trame-theme', 'dark')")
        page = ctx.new_page(); page.on("pageerror", lambda e: erreurs.append(str(e)))
        page.goto(trame + "/donnees"); page.wait_for_function("window.DeckMaker && DeckMaker.utils")
        pid = page.evaluate(CREER)
        page.goto(trame + "/projets/" + pid); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='tk']")
        return page, pid

    yield ouvrir
    for c in ctxs:
        c.close()
    assert not erreurs, erreurs


def td(page, r, k, eid="tn"):
    return page.locator(f'.dm-workspace-slide [data-dm-element-id="{eid}"] td[data-dm-row="r{r}"][data-dm-col="c{k}"]')


def fx(page):
    return page.locator(".dm-fx__input")


def cel(p, r, k, eid="tn"):
    t = next(e for s in p["slides"] for e in s["elements"] if e["elementId"] == eid)
    return t["content"]["rows"][r - 1]["cells"][f"c{k}"]


def capture(page, nom):
    if PREUVES:
        os.makedirs(PREUVES, exist_ok=True)
        page.screenshot(path=os.path.join(PREUVES, f"{nom}_{SUFFIXE}.png"))


def touches(page, *seq):
    for k in seq:
        page.keyboard.press(k)


def reperes(page):
    """Cellules entourées (repères d'interface), par adresse « rNcK », et cellule de la référence en cours (navigation)."""
    return page.evaluate("""() => ({ refs: [...document.querySelectorAll('.dm-workspace-slide [data-dm-element-id="tn"] td.dm-fx-ref')]
        .map(n => n.getAttribute('data-dm-row') + n.getAttribute('data-dm-col')).sort(),
      nav: [...document.querySelectorAll('.dm-workspace-slide td.dm-fx-ref--nav')].map(n => n.getAttribute('data-dm-row') + n.getAttribute('data-dm-col')).sort(),
      miniatures: document.querySelectorAll('.dm-workspace-thumb .dm-fx-ref, .dm-workspace-thumb .dm-fx-ref--nav').length })""")


SOURCES = [(1, 1, 10), (2, 1, 20), (3, 1, 30)] + [(r, 2, r) for r in range(2, 10)]


def sources_intactes(p):
    for r, k, v in SOURCES:
        assert cel(p, r, k)["value"] == v and "formula" not in cel(p, r, k), ("source modifiée", r, k, cel(p, r, k))


def test_protections_tableau_verrouille_et_cellule_liee_formule_valide(scene_n):
    """Contrôle préliminaire : une formule VALIDE (=1+1) ne s'écrit ni dans un tableau verrouillé ni dans une cellule liée."""
    page, pid = scene_n()
    avant = projet(page, pid)
    calc(page, False)
    td(page, 1, 1, "tl").click(); page.keyboard.type("=1+1"); page.keyboard.press("Enter")
    expect(td(page, 1, 1, "tl")).to_have_text("5")
    page.keyboard.press("Escape")
    td(page, 1, 1, "tk").click(); page.keyboard.type("=1+1"); page.keyboard.press("Enter")
    page.keyboard.press("Escape")
    calc(page, True)
    td(page, 2, 1, "tl").click(); expect(fx(page)).to_have_attribute("readonly", "")
    fx(page).click(); page.keyboard.type("=1+1"); page.keyboard.press("Enter"); expect(td(page, 2, 1, "tl")).to_have_text("6")
    page.keyboard.press("Escape")
    apres = projet(page, pid)
    assert apres == avant, "projet modifié par une saisie sur une cellule protégée"
    assert apres["trame"]["revision"] == avant["trame"]["revision"]
    capture(page, "protections_verrou_liaison")


def test_cellule_fleches_plages_f2_contours_calcul_off(scene_n):
    """Édition DANS la cellule (Calcul OFF, sombre) : =B9+B8 par les flèches sans accumulation, =SOMME(B2:B9) par Maj+flèches
    (extension, réduction), =A1+A1, limites du tableau, F2 (édition / pointage), Échap, contours, F5."""
    page, pid = scene_n(sombre=True)
    calc(page, False)
    td(page, 1, 3).click(); page.keyboard.type("=")
    page.keyboard.press("ArrowDown"); expect(td(page, 1, 3)).to_have_text("=C2")                 # destination C1 → C2
    touches(page, *["ArrowDown"] * 7); expect(td(page, 1, 3)).to_have_text("=C9")              # remplacée, jamais accumulée
    page.keyboard.press("ArrowLeft"); expect(td(page, 1, 3)).to_have_text("=B9")
    visible(page, "Calcul OFF : formule en cours"); expect(fx(page)).to_have_value("=B9")         # barre synchronisée
    rp = reperes(page); assert rp["refs"] == ["r9c2"] and rp["nav"] == ["r9c2"] and rp["miniatures"] == 0, rp
    capture(page, "cellule_navigation_simple")
    page.keyboard.type("+"); touches(page, *["ArrowDown"] * 7, "ArrowLeft")
    expect(td(page, 1, 3)).to_have_text("=B9+B8")
    rp = reperes(page); assert rp["refs"] == ["r8c2", "r9c2"] and rp["nav"] == ["r8c2"], rp           # deux couleurs distinctes
    page.keyboard.press("Enter"); expect(td(page, 1, 3)).to_have_text("17")
    masquee(page, "Calcul OFF après validation"); assert reperes(page)["refs"] == [] and reperes(page)["nav"] == []
    # plage : =SOMME(B2:B9), extension, réduction, changement de direction
    td(page, 2, 3).click(); page.keyboard.type("=SOMME("); expect(page.locator(AC)).to_be_hidden()
    page.keyboard.press("ArrowLeft"); expect(td(page, 2, 3)).to_have_text("=SOMME(B2")
    touches(page, *["Shift+ArrowDown"] * 7); expect(td(page, 2, 3)).to_have_text("=SOMME(B2:B9")
    page.keyboard.press("Shift+ArrowUp"); expect(td(page, 2, 3)).to_have_text("=SOMME(B2:B8")
    page.keyboard.press("Shift+ArrowLeft"); expect(td(page, 2, 3)).to_have_text("=SOMME(A2:B8")    # rectangle
    page.keyboard.press("Shift+ArrowRight"); page.keyboard.press("Shift+ArrowDown"); expect(td(page, 2, 3)).to_have_text("=SOMME(B2:B9")
    rp = reperes(page); assert rp["nav"] == sorted(f"r{r}c2" for r in range(2, 10)), rp
    capture(page, "cellule_plage_maj_fleches")
    page.keyboard.type(")"); page.keyboard.press("Enter"); expect(td(page, 2, 3)).to_have_text("44")
    # références répétées
    td(page, 3, 3).click(); page.keyboard.type("="); touches(page, "ArrowLeft", "ArrowLeft", "ArrowUp", "ArrowUp")
    page.keyboard.type("+"); touches(page, "ArrowLeft", "ArrowLeft", "ArrowUp", "ArrowUp")
    expect(td(page, 3, 3)).to_have_text("=A1+A1"); page.keyboard.press("Enter"); expect(td(page, 3, 3)).to_have_text("20")
    # limites du tableau puis annulation : rien d'écrit
    td(page, 4, 3).click(); page.keyboard.type("="); touches(page, *["ArrowUp"] * 12, *["ArrowLeft"] * 5)
    expect(td(page, 4, 3)).to_have_text("=A1"); page.keyboard.press("Escape"); expect(td(page, 4, 3)).to_have_text(VIDE)
    # F2 : formule existante → mode édition (flèches = curseur) ; F2 → pointage
    td(page, 1, 3).click(); page.keyboard.press("F2"); expect(td(page, 1, 3)).to_have_text("=B9+B8")
    page.keyboard.press("ArrowLeft"); expect(td(page, 1, 3)).to_have_text("=B9+B8")              # curseur seulement
    page.keyboard.press("End"); page.keyboard.type("+"); page.keyboard.press("F2")
    page.keyboard.press("ArrowLeft"); expect(td(page, 1, 3)).to_have_text("=B9+B8+B1")            # pointage depuis C1
    page.keyboard.press("F2"); page.keyboard.press("ArrowLeft"); expect(td(page, 1, 3)).to_have_text("=B9+B8+B1")
    page.keyboard.press("Escape"); expect(td(page, 1, 3)).to_have_text("17")                     # annulée
    p = enregistrer(page, pid)
    assert cel(p, 1, 3)["formula"]["expr"] == "=B9+B8" and cel(p, 1, 3)["value"] == 17
    assert cel(p, 2, 3)["formula"]["expr"] == "=SOMME(B2:B9)" and cel(p, 2, 3)["value"] == 44
    assert cel(p, 3, 3)["formula"]["expr"] == "=A1+A1" and cel(p, 3, 3)["value"] == 20
    assert cel(p, 4, 3)["value"] is None and "formula" not in cel(p, 4, 3)
    sources_intactes(p)
    page.reload(); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='tn']")
    expect(td(page, 1, 3)).to_have_text("17"); expect(td(page, 2, 3)).to_have_text("44")


def test_barre_fx_calcul_on_autocompletion_imbrication(scene_n):
    """Barre fx (Calcul ON) : priorité de l'autocomplétion (↑↓, ←→ sans pointage), =SOMME(A1:A3)+B9 et
    =SOMME(A1;SOMME(A2:A3)) construites aux flèches après une fonction insérée ; édition en cellule Calcul ON ; Undo/Redo."""
    page, pid = scene_n()
    calc(page, True)
    td(page, 7, 3).click(); fx(page).click(); page.keyboard.type("=SO")
    expect(page.locator(AC)).to_be_visible(); page.keyboard.press("ArrowDown")
    expect(fx(page)).to_have_value("=SO")                                                          # ↓ = proposition suivante
    page.keyboard.press("ArrowLeft"); expect(fx(page)).to_have_value("=SO")   # menu ouvert : ← = curseur (liste V136 recalculée), jamais de pointage
    page.keyboard.press("End"); page.keyboard.press("Backspace"); page.keyboard.press("Backspace")
    page.keyboard.type("SOMME("); page.keyboard.press("ArrowLeft"); expect(fx(page)).to_have_value("=SOMME(B7")
    touches(page, "ArrowLeft", *["ArrowUp"] * 6); expect(fx(page)).to_have_value("=SOMME(A1")
    touches(page, "Shift+ArrowDown", "Shift+ArrowDown"); expect(fx(page)).to_have_value("=SOMME(A1:A3")
    capture(page, "barre_plage_contours")
    page.keyboard.type(")+"); touches(page, "ArrowDown", "ArrowDown", "ArrowLeft"); expect(fx(page)).to_have_value("=SOMME(A1:A3)+B9")
    page.keyboard.press("Enter"); expect(td(page, 7, 3)).to_have_text("69")
    # imbrication : l'autocomplétion insère la fonction, puis les flèches pointent les références
    td(page, 6, 3).click(); fx(page).click(); page.keyboard.type("=SOMME(")
    touches(page, "ArrowLeft", "ArrowLeft", *["ArrowUp"] * 5); page.keyboard.type(";SO")
    expect(page.locator(AC)).to_be_visible(); page.keyboard.press("Enter"); expect(fx(page)).to_have_value("=SOMME(A1;SOMME(")
    touches(page, "ArrowLeft", "ArrowLeft", *["ArrowUp"] * 4, "Shift+ArrowDown"); expect(fx(page)).to_have_value("=SOMME(A1;SOMME(A2:A3")
    page.keyboard.type("))"); page.keyboard.press("Enter"); expect(td(page, 6, 3)).to_have_text("60")
    # édition en cellule, Calcul ON
    td(page, 8, 3).click(); page.keyboard.type("="); page.keyboard.press("ArrowLeft"); expect(td(page, 8, 3)).to_have_text("=B8")
    page.keyboard.press("Enter"); expect(td(page, 8, 3)).to_have_text("8"); visible(page, "Calcul ON")
    page.keyboard.press("Escape")
    page.keyboard.press("Control+z"); expect(td(page, 8, 3)).to_have_text(VIDE)
    page.keyboard.press("Control+y"); expect(td(page, 8, 3)).to_have_text("8")
    p = enregistrer(page, pid)
    assert cel(p, 7, 3)["formula"]["expr"] == "=SOMME(A1:A3)+B9" and cel(p, 7, 3)["value"] == 69
    assert cel(p, 6, 3)["formula"]["expr"] == "=SOMME(A1;SOMME(A2:A3))" and cel(p, 6, 3)["value"] == 60
    assert cel(p, 8, 3)["formula"]["expr"] == "=B8" and cel(p, 8, 3)["value"] == 8
    sources_intactes(p)
