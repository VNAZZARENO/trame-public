"""P11-03 PATCH (V136) — token complet autour du curseur (D1) et références de cellules (D2), vrai Workspace, vrai moteur.

Scène synthétique : tableau « ts » 19 colonnes × 3 lignes (A1:A3 = 10, 20, 30 ; S1 = 7), tableau verrouillé « tl ».
Le symbole « | » des docstrings désigne le curseur.
"""
from __future__ import annotations

import os
import re

import pytest
from playwright.sync_api import expect

from test_patch1_barre_formule import calc, enregistrer, masquee, projet, trame, visible  # noqa: F401

PREUVES = os.environ.get("TRAME_P1103P_PREUVES")
SUFFIXE = os.environ.get("TRAME_P1103P_SUFFIXE", "apres")
AC = ".dm-fx__ac"
VIDE = re.compile(r"^(|Non renseigné)$")   # cellule vide (texte d'invite existant)

CREER = """async () => {
  const U = DeckMaker.utils;
  const p = await (await fetch('api/projets', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ nom: 'P11-03 patch tokens (synthétique)', auteur: 'Test' }) })).json();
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
  const ligne = (a, s) => { const v = new Array(19).fill(null); v[0] = a; if (s !== undefined) v[18] = s; return v; };
  const ts = tableau('ts', L(.03, .05, .94, .3), 19, [ligne(10, 7), ligne(20), ligne(30)]);
  const tl = tableau('tl', L(.05, .6, .3, .25), 2, [[5, 1], [6, 2]]); tl.locked = true;
  projet.slides[0].elements = [ts, tl];
  const r = await fetch('api/projets/' + p.projectId, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ projet, auteur: 'Test', base: projet.trame.revision }) });
  if (!r.ok) throw Error(await r.text());
  return p.projectId;
}"""


@pytest.fixture
def scene_s(navigateur, trame):
    ctxs, erreurs = [], []

    def ouvrir(sombre=False):
        ctx = navigateur.new_context(viewport={"width": 1600, "height": 1000}); ctxs.append(ctx)
        ctx.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
        if sombre:
            ctx.add_init_script("localStorage.setItem('trame-theme', 'dark')")
        page = ctx.new_page(); page.on("pageerror", lambda e: erreurs.append(str(e)))
        page.goto(trame + "/donnees"); page.wait_for_function("window.DeckMaker && DeckMaker.utils")
        pid = page.evaluate(CREER)
        page.goto(trame + "/projets/" + pid); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='tl']")
        return page, pid

    yield ouvrir
    for c in ctxs:
        c.close()
    assert not erreurs, erreurs


def td(page, r, k, eid="ts"):
    return page.locator(f'.dm-workspace-slide [data-dm-element-id="{eid}"] td[data-dm-row="r{r}"][data-dm-col="c{k}"]')


def fx(page):
    return page.locator(".dm-fx__input")


def cel(p, r, k, eid="ts"):
    t = next(e for s in p["slides"] for e in s["elements"] if e["elementId"] == eid)
    return t["content"]["rows"][r - 1]["cells"][f"c{k}"]


def capture(page, nom):
    if PREUVES:
        os.makedirs(PREUVES, exist_ok=True)
        page.screenshot(path=os.path.join(PREUVES, f"{nom}_{SUFFIXE}.png"))


def curseur(page, texte, pos):
    """Brouillon dans la barre puis curseur à « pos » (événement keyup réel : même chemin qu'un déplacement au clavier)."""
    fx(page).fill(texte)
    page.evaluate("p => { const i = document.querySelector('.dm-fx__input'); i.setSelectionRange(p, p); i.dispatchEvent(new KeyboardEvent('keyup', { key: 'ArrowLeft', bubbles: true })); }", pos)


def caret_cellule(page, pos):
    """Curseur placé dans l'éditeur de la cellule (comme un clic) : la touche Début suit la ligne VISUELLE d'une cellule étroite."""
    page.evaluate("""p => { const ce = document.querySelector('.dm-workspace-slide [contenteditable]'), n = ce.firstChild, r = document.createRange();
      r.setStart(n, p); r.collapse(true); const s = getSelection(); s.removeAllRanges(); s.addRange(r); }""", pos)


def caret_barre(page):
    return page.evaluate("() => document.querySelector('.dm-fx__input').selectionStart")


def ouvert(page, nom):
    expect(page.locator(AC)).to_be_visible()
    noms = page.locator(f"{AC} .dm-fx__ac-item").evaluate_all("ns => ns.map(n => n.getAttribute('data-name'))")
    assert nom in noms, noms


def test_barre_fx_d1_token_complet_d2_references(scene_s):
    """Barre fx (Calcul ON) : matrice A (insertion = token complet, parenthèse jamais doublée, curseur après « ( »),
    matrice B (aucune proposition sur une référence), Échap au milieu d'un nom, proposition obsolète jamais appliquée."""
    page, pid = scene_s()
    calc(page, True)
    td(page, 2, 3).click(); fx(page).click()
    # A. intégrité des fonctions (clavier et souris)
    for texte, pos, nom, attendu, car, souris in (
            ("=SO", 3, "SOMME", "=SOMME(", 7, False),
            ("=SOMME(A1:A3)", 3, "SOMME", "=SOMME(A1:A3)", 7, False),                 # D1
            ("=SOMME(A1:A3)", 6, "SOMME", "=SOMME(A1:A3)", 7, True),
            ("=1+SOMME(A1)+5", 5, "SOMME", "=1+SOMME(A1)+5", 9, False),
            ("=SOMME(A1;SOMME(A2:A3))", 12, "SOMME", "=SOMME(A1;SOMME(A2:A3))", 16, True),
            ("=PERF_SOURCE(", 8, "PERF_SOURCE", "=PERF_SOURCE(", 13, False),
            ("=so(A1)", 3, "SOMME", "=SOMME(A1)", 7, False)):                          # minuscules, « ( » existante
        curseur(page, texte, pos); ouvert(page, nom)
        if souris:
            page.locator(f"{AC} .dm-fx__ac-item[data-name='{nom}']").click()
        else:
            while page.locator(f"{AC} .dm-fx__ac-item--on").get_attribute("data-name") != nom:
                page.keyboard.press("ArrowDown")
            page.keyboard.press("Enter")
        expect(fx(page)).to_have_value(attendu); assert caret_barre(page) == car, (texte, caret_barre(page))
        expect(page.locator(AC)).to_be_hidden(); expect(fx(page)).to_be_focused()
    capture(page, "barre_d1_insertion_token_complet")
    # B. références : aucune proposition, formule intacte
    for texte, pos in (("=S1+5", 2), ("=A12", 2), ("=$S1", 3), ("=S$1", 2), ("=$S$1", 3), ("=S1:S9", 5),
                       ("=SOMME(A1;S1)", 11), ("=AB12+1", 3), ("=SOMME(AB1:AB9)", 9)):
        curseur(page, texte, pos); expect(page.locator(AC)).to_be_hidden(); expect(fx(page)).to_have_value(texte)
    # C. chaînes, texte, inconnues
    for texte, pos in (('="SO"', 4), ('="a""SO', 7), ("=XYZ", 4), ("SO", 2)):
        curseur(page, texte, pos); expect(page.locator(AC)).to_be_hidden()
    # Échap au milieu d'un nom : fermé, brouillon et curseur conservés, aucune réouverture au keyup suivant
    curseur(page, "=SOMME(A1)", 3); ouvert(page, "SOMME")
    page.keyboard.press("Escape")
    expect(page.locator(AC)).to_be_hidden(); expect(fx(page)).to_have_value("=SOMME(A1)"); assert caret_barre(page) == 3
    page.evaluate("() => document.querySelector('.dm-fx__input').dispatchEvent(new KeyboardEvent('keyup', { key: 'Escape', bubbles: true }))")
    expect(page.locator(AC)).to_be_hidden()
    # proposition obsolète : le brouillon a changé sans nouvel événement → Entrée ne réécrit jamais l'ancienne formule
    curseur(page, "=SO", 3); ouvert(page, "SOMME")
    page.evaluate("() => { document.querySelector('.dm-fx__input').value = '=1+1'; }")
    page.keyboard.press("Enter")
    expect(fx(page)).to_have_value("=1+1")
    page.keyboard.press("Escape")
    # formules réellement enregistrées (vrai moteur)
    td(page, 1, 2).click(); fx(page).click(); curseur(page, "=SOMME(A1:A3)", 3); page.keyboard.press("Tab")
    expect(fx(page)).to_have_value("=SOMME(A1:A3)"); page.keyboard.press("Enter"); expect(td(page, 1, 2)).to_have_text("60")
    td(page, 2, 2).click(); fx(page).click(); curseur(page, "=1+SOMME(A1)+5", 5); page.keyboard.press("Enter")
    page.keyboard.press("Enter"); expect(td(page, 2, 2)).to_have_text("16")
    td(page, 3, 2).click(); fx(page).click(); curseur(page, "=SOMME(A1;SOMME(A2:A3))", 12); page.keyboard.press("Enter")
    page.keyboard.press("Enter"); expect(td(page, 3, 2)).to_have_text("60")
    td(page, 1, 3).click(); fx(page).click(); curseur(page, "=S1+5", 2); expect(page.locator(AC)).to_be_hidden()
    page.keyboard.press("Enter"); expect(td(page, 1, 3)).to_have_text("12")
    p = enregistrer(page, pid)
    assert cel(p, 1, 2)["formula"]["expr"] == "=SOMME(A1:A3)" and cel(p, 1, 2)["value"] == 60
    assert cel(p, 2, 2)["formula"]["expr"] == "=1+SOMME(A1)+5" and cel(p, 2, 2)["value"] == 16
    assert cel(p, 3, 2)["formula"]["expr"] == "=SOMME(A1;SOMME(A2:A3))" and cel(p, 3, 2)["value"] == 60
    assert cel(p, 1, 3)["formula"]["expr"] == "=S1+5" and cel(p, 1, 3)["value"] == 12
    assert [cel(p, r, 1)["value"] for r in (1, 2, 3)] == [10, 20, 30] and cel(p, 1, 19)["value"] == 7
    assert "formula" not in cel(p, 1, 19) and "formula" not in cel(p, 1, 1)


def test_cellule_d1_d2_echap_undo_f5(scene_s):
    """Édition DANS la cellule (Calcul OFF) : D1 (nom complété au milieu d'un nom existant), D2 (« S » devant 1+5 = S1),
    Échap au milieu d'un nom, curseur réel après « ( », Undo/Redo, F5."""
    page, pid = scene_s(sombre=True)
    calc(page, False)
    td(page, 2, 3).click(); page.keyboard.type("=MME(A1:A3)")
    caret_cellule(page, 1); page.keyboard.type("SO")   # =SO|MME(A1:A3)
    ouvert(page, "SOMME"); capture(page, "cellule_d1_liste_milieu_du_nom")
    page.keyboard.press("Enter")
    expect(td(page, 2, 3)).to_have_text("=SOMME(A1:A3)")
    assert page.evaluate("() => { const s = getSelection(); return s.focusOffset; }") == 7
    page.keyboard.press("Enter"); expect(td(page, 2, 3)).to_have_text("60"); masquee(page, "Calcul OFF après validation")
    td(page, 3, 3).click(); page.keyboard.type("=1+5"); caret_cellule(page, 1)
    page.keyboard.type("S")                                                       # =S|1+5 → référence S1
    expect(page.locator(AC)).to_be_hidden(); capture(page, "cellule_d2_reference_sans_liste")
    page.keyboard.press("Enter"); expect(td(page, 3, 3)).to_have_text("12")
    td(page, 1, 3).click(); page.keyboard.type("=MME(A1)"); caret_cellule(page, 1)
    page.keyboard.type("SO"); ouvert(page, "SOMME")
    page.keyboard.press("Escape"); expect(page.locator(AC)).to_be_hidden(); expect(td(page, 1, 3)).to_have_text("=SOMME(A1)")
    page.keyboard.press("Escape"); expect(td(page, 1, 3)).to_have_text(VIDE)       # second Échap : édition annulée
    page.keyboard.press("Control+z"); expect(td(page, 3, 3)).to_have_text(VIDE)
    page.keyboard.press("Control+y"); expect(td(page, 3, 3)).to_have_text("12")
    p = enregistrer(page, pid)
    assert cel(p, 2, 3)["formula"]["expr"] == "=SOMME(A1:A3)" and cel(p, 2, 3)["value"] == 60
    assert cel(p, 3, 3)["formula"]["expr"] == "=S1+5" and cel(p, 3, 3)["value"] == 12
    page.reload(); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='ts']")
    expect(td(page, 3, 3)).to_have_text("12"); expect(td(page, 2, 3)).to_have_text("60")


def test_cellules_protegees_tableau_verrouille(scene_s):
    """Tableau verrouillé : aucune édition, aucune proposition, en cellule (OFF) comme dans la barre (ON) ; projet inchangé."""
    page, pid = scene_s()
    avant = projet(page, pid)
    calc(page, False)
    td(page, 1, 1, "tl").click(); page.keyboard.type("=SO")
    # comportement EXISTANT (non modifié) : un éditeur peut s'ouvrir sur un tableau verrouillé, mais l'écriture est refusée ;
    # l'autocomplétion suit le signal de blocage : aucune proposition, et Entrée n'écrit rien
    expect(page.locator(AC)).to_be_hidden()
    page.keyboard.press("Enter"); expect(td(page, 1, 1, "tl")).to_have_text("5")
    calc(page, True)
    td(page, 1, 2, "tl").click(); visible(page, "Calcul ON, tableau verrouillé")
    expect(fx(page)).to_have_attribute("readonly", "")
    fx(page).click(); page.keyboard.type("=SO"); expect(page.locator(AC)).to_be_hidden(); expect(fx(page)).to_have_value("1")
    capture(page, "protegee_tableau_verrouille")
    page.keyboard.press("Escape")
    assert projet(page, pid) == avant
