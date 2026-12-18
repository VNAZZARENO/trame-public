"""PHASE 10 — PATCH 1 : affichage CONDITIONNEL de la barre de formule (fx) entre le ruban et le Workspace.

Règle testée : la barre n'apparaît que lorsqu'une cellule de tableau peut réellement y être consultée ou éditée
(une seule cellule active d'un seul tableau, ou une saisie dans une cellule reflétée par la barre). Masquée, elle
n'occupe AUCUNE hauteur : le canevas commence directement sous le ruban et récupère l'espace (zoom ajusté).
Vrai Workspace, vrai moteur de formules (capacité trame-calc-1 activée), serveur FastAPI isolé, faux DataLoader,
données exclusivement synthétiques. Variable TRAME_PATCH1_PREUVES : dossier des captures et mesures (facultatif)."""
import json
import os
import re
import threading
from pathlib import Path

import pytest
from playwright.sync_api import expect

from conftest import ServeurLocal
from test_phase5_sidebar_donnees import _FauxDataLoader
from test_panneau_donnees import _lancer_trame

PREUVES = os.environ.get("TRAME_PATCH1_PREUVES")
FX = ".dm-fx"
PNG = ("data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")


@pytest.fixture(scope="module")
def trame(tmp_path_factory):
    faux = ServeurLocal(("127.0.0.1", 0), _FauxDataLoader)
    threading.Thread(target=faux.serve_forever, daemon=True).start()
    old = os.environ.get("TRAME_PHASE6_CALCULATIONS"); os.environ["TRAME_PHASE6_CALCULATIONS"] = "1"
    try:
        server, url = _lancer_trame(tmp_path_factory.mktemp("patch1-fx"), f"http://127.0.0.1:{faux.server_address[1]}/api")
    finally:
        if old is None: os.environ.pop("TRAME_PHASE6_CALCULATIONS", None)
        else: os.environ["TRAME_PHASE6_CALCULATIONS"] = old
    yield url
    server.should_exit = True; faux.shutdown()


@pytest.fixture
def scene(navigateur, trame):
    """Présentation synthétique : slide 1 = tableau 3 × 3 (nombres), graphique, forme, image, zone de texte ; slide 2 = second tableau."""
    contexts, erreurs = [], []

    def ouvrir(largeur=1600, hauteur=1000, sombre=False):
        ctx = navigateur.new_context(viewport={"width": largeur, "height": hauteur})
        contexts.append(ctx)
        ctx.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
        if sombre:
            ctx.add_init_script("localStorage.setItem('trame-theme', 'dark')")   # préférence réelle lue par base.html
        page = ctx.new_page()
        page.on("pageerror", lambda e: erreurs.append(str(e)))
        page.goto(trame + "/donnees")
        page.wait_for_function("window.DeckMaker && DeckMaker.utils")
        pid = page.evaluate("""async png => {
          const U = DeckMaker.utils;
          const p = await (await fetch('api/projets', { method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ nom: 'PATCH 1 barre fx synthétique', auteur: 'Test' }) })).json();
          const projet = await (await fetch('api/projets/' + p.projectId)).json();
          function tableau(id, layout) {
            const e = U.createElement('table'); e.elementId = id; e.layout = layout;
            const proto = structuredClone(e.style.columnStyles.c1);
            e.content.columns = ['c1', 'c2', 'c3'].map((k, i) => ({ columnKey: k, header: 'Col ' + (i + 1) }));
            e.content.rows = [[10, 5, 1], [20, 4, 2], [30, 3, 3]].map((v, r) => ({ rowKey: 'r' + (r + 1),
              cells: Object.fromEntries(e.content.columns.map((c, ci) => [c.columnKey, { value: v[ci], bindingId: null }])) }));
            e.style.columnStyles = Object.fromEntries(e.content.columns.map(c => [c.columnKey, structuredClone(proto)]));
            e.bindings = [];
            return e;
          }
          const L = (x, y, w, h) => ({ x, y, width: w, height: h, rotation: 0 });
          const g = U.createElement('chart'); g.elementId = 'g0'; g.layout = L(.55, .05, .4, .35);
          const s = U.createElement('shape'); s.elementId = 's0'; s.layout = L(.05, .55, .18, .2);
          const im = U.createElement('image'); im.elementId = 'i0'; im.layout = L(.3, .55, .15, .2); im.content.src = png; im.content.alt = 'pixel';
          const x = U.createElement('text'); x.elementId = 'x0'; x.layout = L(.55, .55, .35, .12);
          projet.slides[0].elements = [tableau('t0', L(.05, .05, .4, .35)), g, s, im, x];
          const s2 = U.createBlankSlide(); s2.elements = [tableau('t1', L(.1, .1, .4, .35))]; projet.slides.push(s2);
          const r = await fetch('api/projets/' + p.projectId, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ projet, auteur: 'Test', base: projet.trame.revision }) });
          if (!r.ok) throw Error(await r.text());
          return p.projectId;
        }""", PNG)
        page.goto(trame + "/projets/" + pid)
        page.wait_for_selector(".dm-workspace-slide")
        page.wait_for_function("() => document.querySelector('.dm-workspace-slide [data-dm-element-id=\"t0\"]')")
        return page, pid

    yield ouvrir
    for c in contexts:
        c.close()
    assert not erreurs, erreurs


# ---- utilitaires ----------------------------------------------------------------------------------------------------

def etat(page):
    """Mesures réelles de la disposition : barre visible ou non, hauteur occupée, haut du canevas, slide, échelle.
    Après un geste du pointeur, l'affichage est reporté (fenêtre du double-clic) : on mesure l'état stabilisé."""
    page.wait_for_function("() => { const b = document.querySelector('.dm-fx'); return !b || !b.hasAttribute('data-dm-fx-attente'); }")
    return page.evaluate("""() => {
      const r = n => { if (!n) return null; const b = n.getBoundingClientRect(); return { x: b.x, y: b.y, w: b.width, h: b.height, bottom: b.bottom }; };
      const bar = document.querySelector('.dm-fx'), main = document.querySelector('.dm-workspace-main');
      const canvas = document.querySelector('.dm-workspace-canvas'), slide = document.querySelector('.dm-workspace-slide');
      const visible = !!bar && bar.getClientRects().length > 0 && getComputedStyle(bar).display !== 'none';
      return { visible, barH: visible ? bar.getBoundingClientRect().height : 0, fxClass: main.classList.contains('dm-workspace-main--fx'),
        main: r(main), canvas: r(canvas), slide: r(slide), address: (document.querySelector('.dm-fx__address') || {}).textContent || null,
        canvasScroll: { w: canvas.scrollWidth - canvas.clientWidth, h: canvas.scrollHeight - canvas.clientHeight },
        sel: [...document.querySelectorAll('.dm-workspace-slide .dm-workspace-el--selected')].map(n => n.getAttribute('data-dm-element-id')),
        cellsSel: document.querySelectorAll('.dm-workspace-slide .dm-workspace-cell--selected').length,
        focus: document.activeElement ? document.activeElement.className || document.activeElement.tagName : null,
        bodyOverflow: document.documentElement.scrollHeight - innerHeight };
    }""")


def noeud(page, eid):
    return page.locator(f'.dm-workspace-slide [data-dm-element-id="{eid}"]')


def cellule(page, row, col, eid="t0"):
    return noeud(page, eid).locator(f'td[data-dm-row="r{row}"][data-dm-col="c{col}"]')


def clic_objet(page, eid, fx_=0.5, fy=0.5):
    b = noeud(page, eid).bounding_box()
    page.mouse.click(b["x"] + b["width"] * fx_, b["y"] + b["height"] * fy)


def clic_vide(page):
    b = page.locator(".dm-workspace-slide").bounding_box()
    page.mouse.click(b["x"] + b["width"] * .5, b["y"] + b["height"] * .47)   # zone vide, loin des notifications (bas à droite)


def calc(page, on=True):
    b = page.locator("[data-ref=btnCalc]")
    if (b.get_attribute("aria-checked") == "true") != on:
        b.click()
    expect(b).to_have_attribute("aria-checked", "true" if on else "false")


def fx(page):
    return page.get_by_role("textbox", name="Contenu de la cellule", exact=True)


def projet(page, pid):
    return page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)


def enregistrer(page, pid):
    page.keyboard.press("Escape")
    clic_vide(page)
    with page.expect_response(lambda r: r.request.method == "PUT" and "/api/projets/" in r.url) as rep:
        page.keyboard.press("Control+s")
    assert rep.value.ok, rep.value.text()
    return projet(page, pid)


def preuve(page, nom, data=None):
    if not PREUVES:
        return
    d = Path(PREUVES)
    (d / "captures").mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(d / "captures" / f"{nom}.png"))
    if data is not None:
        (d / "mesures").mkdir(parents=True, exist_ok=True)
        (d / "mesures" / f"{nom}.json").write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")


def masquee(page, ctx):
    e = etat(page)
    assert not e["visible"] and e["barH"] == 0 and not e["fxClass"], ctx + " " + json.dumps(e)
    assert abs(e["canvas"]["y"] - e["main"]["y"]) <= 1, (ctx, "espace résiduel entre le ruban et le canevas", e)
    return e


def selon_calcul(page, ctx, adresse=None):
    """P11-23 : hors saisie de formule, la barre est visible si et seulement si le mode Calcul est actif."""
    if page.locator("[data-ref=btnCalc]").get_attribute("aria-checked") == "true":
        return visible(page, ctx, adresse)
    return masquee(page, ctx)


def visible(page, ctx, adresse=None):
    e = etat(page)
    assert e["visible"] and e["barH"] > 20 and e["fxClass"], ctx + " " + json.dumps(e)
    assert abs(e["canvas"]["y"] - (e["main"]["y"] + e["barH"])) <= 1, (ctx, "canevas juste sous la barre", e)
    if adresse:
        assert e["address"] == adresse, (ctx, e)
    return e


# ---- A. reproduction avant / après -----------------------------------------------------------------------------------

def test_reproduction_graphique_selectionne_mode_calcul_desactive(scene):
    """Défaut V109 : à l'ouverture et avec un graphique sélectionné (mode Calcul désactivé), la barre reste affichée."""
    page, pid = scene()
    calc(page, False)
    avant = projet(page, pid)
    e0 = masquee(page, "ouverture, aucune sélection")
    preuve(page, "A_ouverture_sans_selection", e0)
    clic_objet(page, "g0")
    expect(noeud(page, "g0")).to_have_class(re.compile(r"dm-workspace-el--selected"))
    e1 = masquee(page, "graphique sélectionné, mode Calcul désactivé")
    preuve(page, "A_graphique_selectionne", e1)
    page.keyboard.press("Escape")
    assert projet(page, pid) == avant   # sélection seule : rien d'enregistré


# ---- B. matrice des contextes (mode Calcul désactivé puis activé) -----------------------------------------------------

def selectionnes(page):
    return page.evaluate("""() => ({ objets: [...document.querySelectorAll('.dm-workspace-slide .dm-workspace-el--selected')].map(n => n.getAttribute('data-dm-element-id')),
      cellules: document.querySelectorAll('.dm-workspace-slide .dm-workspace-cell--selected').length })""")


@pytest.mark.parametrize("mode_calcul", [False, True], ids=["calcul-off", "calcul-on"])
def test_matrice_des_contextes(scene, mode_calcul):
    page, pid = scene()
    calc(page, mode_calcul)
    avant = projet(page, pid)
    m = {}
    m["aucun objet"] = selon_calcul(page, "aucun objet")["visible"]
    for eid, nom in (("g0", "graphique"), ("s0", "forme"), ("i0", "image"), ("x0", "texte indépendant")):
        clic_objet(page, eid)
        assert selectionnes(page)["objets"] == [eid], (nom, selectionnes(page))
        m[nom] = selon_calcul(page, nom)["visible"]
    clic_vide(page)
    m["zone vide"] = selon_calcul(page, "zone vide")["visible"]
    cellule(page, 2, 2).click()
    m["cellule ordinaire"] = selon_calcul(page, "cellule ordinaire", "B2")["visible"]
    expect(page.locator(".dm-fx__input")).to_have_value("4")
    expect(page.locator(".dm-fx__input")).to_be_enabled()
    page.keyboard.press("Escape")   # Échap sur une cellule : comportement existant, relevé tel quel
    sel = selectionnes(page)
    if sel["cellules"] == 0:
        m["après Échap (aucune cellule) " + json.dumps(sel)] = selon_calcul(page, "tableau sans cellule : " + json.dumps(sel))["visible"]
    else:
        m["après Échap (cellule conservée)"] = selon_calcul(page, "cellule conservée : " + json.dumps(sel))["visible"]
    cellule(page, 1, 1).click()
    cellule(page, 3, 3).click(modifiers=["Shift"])   # plage A1:C3 : la barre suit la cellule active (comportement existant)
    m["plage de cellules"] = selon_calcul(page, "plage de cellules")["visible"]
    clic_objet(page, "g0")
    page.keyboard.down("Control"); clic_objet(page, "s0"); page.keyboard.up("Control")
    assert len(selectionnes(page)["objets"]) == 2, selectionnes(page)
    m["sélection multiple (graphique + forme)"] = selon_calcul(page, "sélection multiple")["visible"]
    cellule(page, 1, 1).click()
    page.keyboard.down("Control"); clic_objet(page, "g0"); page.keyboard.up("Control")
    if len(selectionnes(page)["objets"]) == 2:
        m["sélection multiple (tableau + graphique)"] = selon_calcul(page, "tableau + graphique")["visible"]
    cellule(page, 1, 1).click()
    selon_calcul(page, "avant changement de slide", "A1")
    page.locator(".dm-workspace-thumb").nth(1).click()
    m["changement de slide"] = selon_calcul(page, "slide 2 sans sélection")["visible"]
    cellule(page, 1, 1, "t1").click()
    m["cellule de la slide 2"] = selon_calcul(page, "slide 2, cellule", "A1")["visible"]
    page.locator(".dm-workspace-thumb").nth(0).click()
    m["retour slide 1"] = selon_calcul(page, "retour slide 1")["visible"]
    preuve(page, f"B_matrice_{'calcul_on' if mode_calcul else 'calcul_off'}", m)
    assert projet(page, pid) == avant   # aucune sélection n'écrit dans le projet


def test_mode_calcul_sans_cellule_et_bascule(scene):
    page, pid = scene()
    calc(page, False); masquee(page, "calcul off, rien")
    calc(page, True); visible(page, "activation du mode Calcul sans cellule")
    clic_objet(page, "g0"); visible(page, "mode Calcul + graphique")
    clic_objet(page, "i0"); visible(page, "mode Calcul + image")
    clic_objet(page, "s0"); visible(page, "mode Calcul + forme")
    cellule(page, 1, 2).click(); visible(page, "mode Calcul + cellule", "B1")
    calc(page, False); masquee(page, "sortie du mode Calcul : cellule sélectionnée sans formule en cours")
    expect(page.locator(".dm-fx__input")).to_have_value("5")
    calc(page, True); visible(page, "réactivation", "B1")
    clic_vide(page); visible(page, "zone vide en mode Calcul")


# ---- transitions et non-mutation ------------------------------------------------------------------------------------

def test_transitions_sans_mutation_ni_historique(scene):
    page, pid = scene()
    ecritures = []
    page.on("request", lambda r: ecritures.append(r.url) if r.method in ("PUT", "POST", "PATCH", "DELETE") else None)
    avant = projet(page, pid)
    undo0 = page.locator("[data-ref=btnUndo]").is_disabled()
    pas = []

    def note(nom, attendu):
        e = etat(page)
        pas.append({"etape": nom, "visible": e["visible"], "barH": e["barH"], "canvasY": e["canvas"]["y"], "address": e["address"]})
        assert e["visible"] is attendu, (nom, e)

    clic_vide(page); note("1 zone vide", False)
    clic_objet(page, "g0"); note("1 zone vide -> graphique", False)
    cellule(page, 2, 1).click(); note("2-3 graphique -> tableau / cellule", False)
    clic_objet(page, "g0"); note("6 cellule -> graphique", False)
    cellule(page, 2, 1).click(); clic_objet(page, "s0"); note("7 cellule -> forme", False)
    cellule(page, 2, 1).click(); clic_objet(page, "i0"); note("8 cellule -> image", False)
    cellule(page, 2, 1).click(); clic_vide(page); note("9 cellule -> zone vide", False)
    cellule(page, 2, 1).click(); calc(page, True); note("10 activation Calcul (cellule)", True)
    calc(page, False); note("10 désactivation Calcul (cellule)", False)
    page.keyboard.press("PageDown"); note("11 changement de slide (PageDown)", False)
    page.keyboard.press("PageUp"); note("11 retour slide 1", False)
    preuve(page, "D_transitions", pas)
    assert ecritures == [], ecritures                                   # aucune sauvegarde déclenchée
    assert page.locator("[data-ref=btnUndo]").is_disabled() == undo0   # aucun pas d'annulation
    assert projet(page, pid) == avant                                  # modèle enregistré identique


def test_suppression_undo_redo_sauvegarde_f5_et_autre_presentation(scene):
    page, pid = scene()
    clic_objet(page, "g0"); page.keyboard.press("Delete")
    expect(noeud(page, "g0")).to_have_count(0); masquee(page, "graphique supprimé")
    page.keyboard.press("Control+z"); expect(noeud(page, "g0")).to_have_count(1); masquee(page, "Undo suppression")
    page.keyboard.press("Control+y"); expect(noeud(page, "g0")).to_have_count(0); masquee(page, "Redo suppression")
    page.keyboard.press("Control+z"); expect(noeud(page, "g0")).to_have_count(1)
    cellule(page, 1, 1).click(); masquee(page, "cellule (Calcul OFF)")
    p1 = enregistrer(page, pid)
    masquee(page, "après enregistrement (sélection vidée par le clic en zone vide)")
    page.reload(); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='t0']")
    masquee(page, "F5")
    cellule(page, 1, 1).click(); masquee(page, "après F5, cellule (Calcul OFF)")
    assert projet(page, pid) == p1
    page2, pid2 = scene()
    masquee(page2, "autre présentation à l'ouverture")
    page2.goto(page2.url.rsplit("/projets/", 1)[0] + "/projets/" + pid)
    page2.wait_for_selector(".dm-workspace-slide [data-dm-element-id='t0']")
    masquee(page2, "changement de présentation")


# ---- C. édition réelle des formules : la barre ne disparaît jamais pendant une saisie légitime ------------------------

def c(p, r, k, eid="t0"):
    t = next(e for s in p["slides"] for e in s["elements"] if e["elementId"] == eid)
    return t["content"]["rows"][r - 1]["cells"][f"c{k}"]


def test_edition_des_formules_barre_et_cellule(scene):
    page, pid = scene()
    calc(page, True)
    # 1. création dans la barre : visible pendant toute la saisie, Entrée valide
    cellule(page, 1, 3).click(); visible(page, "cellule cible", "C1")
    fx(page).click(); fx(page).fill("=A1+B1"); visible(page, "saisie d'une formule dans la barre", "C1")
    page.keyboard.press("Enter")
    expect(cellule(page, 1, 3)).to_have_text("15"); visible(page, "après Entrée", "C1")
    expect(fx(page)).to_have_value("=A1+B1")   # 3. consultation : la barre montre la formule, la cellule le résultat
    # 2. modification par la barre puis Échap : rien n'est écrit
    fx(page).click(); fx(page).fill("=A1-B1"); page.keyboard.press("Escape")
    expect(fx(page)).to_have_value("=A1+B1"); expect(cellule(page, 1, 3)).to_have_text("15"); visible(page, "après Échap", "C1")
    # 6. changement de sélection pendant une saisie (mode Calcul désactivé) : règle existante = brouillon abandonné, rien écrit
    cellule(page, 2, 3).click(); fx(page).click(); fx(page).fill("=A2"); clic_objet(page, "g0")
    visible(page, "saisie abandonnée par changement d'objet (Calcul ON)")
    expect(cellule(page, 2, 3)).to_have_text("2")
    cellule(page, 2, 3).click(); expect(fx(page)).to_have_value("2")
    # édition DANS la cellule (double-clic depuis une autre sélection) : la barre reflète la saisie, ne se masque pas
    clic_objet(page, "g0"); visible(page, "graphique avant double-clic (Calcul ON)")
    cellule(page, 2, 3).dblclick()
    expect(page.locator(".dm-workspace-slide [contenteditable]")).to_have_count(1)
    ed = page.locator(".dm-workspace-slide td[data-dm-row='r2'][data-dm-col='c3'] [contenteditable], .dm-workspace-slide td[data-dm-row='r2'][data-dm-col='c3'][contenteditable]")
    expect(ed).to_have_count(1)   # le double-clic vise bien C2 malgré l'apparition de la barre au premier clic
    visible(page, "édition dans la cellule ouverte")
    page.keyboard.press("Control+a"); page.keyboard.type("=A2*B2")
    expect(fx(page)).to_have_value("=A2*B2"); visible(page, "saisie dans la cellule reflétée par la barre")
    page.keyboard.press("Enter")
    expect(cellule(page, 2, 3)).to_have_text("80"); visible(page, "fin d'édition : la barre reprend la cellule active")
    # F2 + Échap dans la cellule : formule restaurée, barre toujours là
    cellule(page, 2, 3).click(); page.keyboard.press("F2"); page.keyboard.type("+1"); visible(page, "F2")
    page.keyboard.press("Escape"); expect(cellule(page, 2, 3)).to_have_text("80"); visible(page, "Échap dans la cellule", "C2")
    # Tabulation : valide et passe à la cellule suivante, barre conservée
    cellule(page, 3, 2).click(); fx(page).click(); fx(page).fill("=B1+B2"); page.keyboard.press("Tab")
    expect(cellule(page, 3, 2)).to_have_text("9"); visible(page, "après Tab", "C3")
    # 7. Undo / Redo (raccourcis existants) : la barre suit la cellule active, valeurs exactes
    clic_vide(page); visible(page, "avant Undo (Calcul ON)")
    page.keyboard.press("Control+z"); expect(cellule(page, 3, 2)).to_have_text("3")
    page.keyboard.press("Control+y"); expect(cellule(page, 3, 2)).to_have_text("9")
    etat_undo = etat(page)
    assert etat_undo["visible"], etat_undo   # P11-23 : Calcul ON → toujours visible
    # 8-10. sauvegarde, F5, réouverture : formules et résultats exacts, barre masquée à l'ouverture
    p = enregistrer(page, pid)
    assert c(p, 1, 3)["formula"]["expr"] == "=A1+B1" and c(p, 1, 3)["value"] == 15
    assert c(p, 2, 3)["formula"]["expr"] == "=A2*B2" and c(p, 2, 3)["value"] == 80
    assert c(p, 3, 2)["formula"]["expr"] == "=B1+B2" and c(p, 3, 2)["value"] == 9
    assert c(p, 1, 1)["value"] == 10 and c(p, 2, 1)["value"] == 20 and "formula" not in c(p, 1, 1)
    page.reload(); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='t0']"); masquee(page, "F5")
    expect(cellule(page, 2, 3)).to_have_text("80")
    cellule(page, 2, 3).click(); masquee(page, "F5 : cellule à formule sélectionnée (Calcul OFF)")
    page.keyboard.press("F2"); visible(page, "F2 sur la formule (Calcul OFF)"); expect(fx(page)).to_have_value("=A2*B2")
    page.keyboard.press("Escape"); masquee(page, "Échap (Calcul OFF)")
    page.goto(page.url); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='t0']"); masquee(page, "réouverture")
    assert projet(page, pid) == p


def test_double_clic_aucun_deplacement_entre_les_deux_clics(scene):
    """Régression trouvée par test_p8_07 (f031564) : le premier clic d'un double-clic faisait apparaître (ou disparaître) la
    barre, la slide était recadrée et le second clic visait une autre cellule. Entre les deux clics, rien ne doit bouger."""
    page, pid = scene()
    avant = projet(page, pid)
    clic_vide(page); masquee(page, "départ sans cellule")
    td = cellule(page, 2, 3); b0 = td.bounding_box()
    x, y = b0["x"] + b0["width"] / 2, b0["y"] + b0["height"] / 2
    page.mouse.click(x, y)
    b1 = td.bounding_box()
    assert abs(b1["x"] - b0["x"]) < .5 and abs(b1["y"] - b0["y"]) < .5, ("la cellule a bougé avant le second clic", b0, b1)
    page.mouse.click(x, y, click_count=2)
    ed = page.locator(".dm-workspace-slide td[data-dm-row='r2'][data-dm-col='c3'] [contenteditable], .dm-workspace-slide td[data-dm-row='r2'][data-dm-col='c3'][contenteditable]")
    expect(ed).to_have_count(1)
    masquee(page, "édition (texte) ouverte par double-clic, Calcul OFF")
    page.keyboard.press("Control+a"); page.keyboard.type("42"); page.keyboard.press("Enter")
    expect(cellule(page, 2, 3)).to_have_text("42"); masquee(page, "après Entrée (Calcul OFF)")
    # sens inverse : cellule active (barre visible) puis premier clic sur un objet → l'objet ne bouge pas avant le second clic
    g = noeud(page, "g0"); g0 = g.bounding_box()
    page.mouse.click(g0["x"] + g0["width"] / 2, g0["y"] + g0["height"] / 2)
    g1 = g.bounding_box()
    assert abs(g1["x"] - g0["x"]) < .5 and abs(g1["y"] - g0["y"]) < .5, ("l'objet a bougé avant le second clic", g0, g1)
    masquee(page, "graphique sélectionné : barre masquée une fois le geste terminé")
    page.keyboard.press("Escape")
    p = enregistrer(page, pid)
    assert c(p, 2, 3)["value"] == 42 and c(p, 3, 3) == c(avant, 3, 3) and c(p, 2, 2) == c(avant, 2, 2)   # seule C2 a changé


# ---- E. disposition : hauteur rendue au canevas, slide centrée, aucun débordement -----------------------------------

MESURE_SEULE = os.environ.get("TRAME_PATCH1_MESURE_SEULE") == "1"   # passage « avant » sur V109 : mesures sans attentes


@pytest.mark.parametrize("taille", [(1920, 1080), (1440, 900), (1280, 720), (1024, 768)], ids=lambda t: f"{t[0]}x{t[1]}")
@pytest.mark.parametrize("theme", ["clair", "sombre"])
def test_disposition_espace_rendu_au_canevas(scene, taille, theme):
    page, pid = scene(taille[0], taille[1], sombre=theme == "sombre")
    assert page.evaluate("() => document.documentElement.getAttribute('data-theme')") == ("dark" if theme == "sombre" else None)
    page.wait_for_timeout(300)
    nom = f"E_{taille[0]}x{taille[1]}_{theme}"
    vide = etat(page); preuve(page, nom + "_1_sans_selection", vide)
    clic_objet(page, "g0"); graphique = etat(page); preuve(page, nom + "_2_graphique", graphique)
    calc(page, True); cellule(page, 1, 1).click(); page.wait_for_timeout(200); cell = etat(page); preuve(page, nom + "_3_cellule", cell)
    calc(page, False); clic_vide(page); page.wait_for_timeout(200); retour = etat(page); preuve(page, nom + "_4_retour_zone_vide", retour)
    if MESURE_SEULE:
        return
    for e, ctx in ((vide, "sans sélection"), (graphique, "graphique"), (retour, "retour")):
        assert not e["visible"] and e["barH"] == 0 and abs(e["canvas"]["y"] - e["main"]["y"]) <= 1, (ctx, e)
    assert cell["visible"] and cell["barH"] > 20 and abs(cell["canvas"]["y"] - cell["main"]["y"] - cell["barH"]) <= 1, cell
    assert abs(vide["canvas"]["h"] - (cell["canvas"]["h"] + cell["barH"])) <= 1, (vide, cell)   # hauteur entière rendue
    assert vide["main"] == cell["main"] == retour["main"]                                     # le ruban ne bouge pas
    assert retour["canvas"] == vide["canvas"] and retour["slide"] == vide["slide"]            # aucun état résiduel
    assert vide["slide"]["h"] >= cell["slide"]["h"] - .5                                     # slide au moins aussi grande
    for e in (vide, cell):
        cx = e["canvas"]["x"] + e["canvas"]["w"] / 2; sx = e["slide"]["x"] + e["slide"]["w"] / 2
        cy = e["canvas"]["y"] + e["canvas"]["h"] / 2; sy = e["slide"]["y"] + e["slide"]["h"] / 2
        assert abs(cx - sx) <= 2 and abs(cy - sy) <= 2, ("slide centrée", e)
        assert e["slide"]["y"] >= e["canvas"]["y"] and e["slide"]["bottom"] <= e["canvas"]["bottom"] + .5, ("slide dans le canevas", e)
        assert e["canvasScroll"]["h"] <= 0 and e["canvasScroll"]["w"] <= 0 and e["bodyOverflow"] <= 0, ("débordement", e)


# ---- P10-21 : la galerie des thèmes ne fait pas réapparaître la barre ------------------------------------------------

def test_galerie_themes_v109_sans_reapparition(scene):
    page, pid = scene()
    clic_objet(page, "g0"); masquee(page, "graphique")
    page.locator(".dm-workspace-ribbon [role=tab]", has_text="Accueil").first.click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Thèmes", exact=True).click()
    expect(page.locator(".dm-themegallery")).to_be_visible()
    masquee(page, "galerie des thèmes ouverte sur un graphique")
    page.keyboard.press("Escape"); expect(page.locator(".dm-themegallery")).to_have_count(0)
    masquee(page, "galerie fermée")


# ---- F. contre-audit V112 : saisie clavier IMMÉDIATE après un clic (aucune attente avant la frappe) -----------------------
# Le report d'affichage (fenêtre du double-clic) ne doit jamais retarder une saisie clavier : focus dans le bon éditeur,
# aucun caractère perdu ni dupliqué, Entrée / Échap avant l'expiration des 500 ms, aucune cellule voisine modifiée.

FOCUS_CELLULE = """([r, c]) => { const a = document.activeElement, td = a && a.closest && a.closest('.dm-workspace-slide td');
  return !!(a && a.isContentEditable && td && td.getAttribute('data-dm-row') === r && td.getAttribute('data-dm-col') === c); }"""


def editeur(page, row, col):
    return page.locator(f".dm-workspace-slide td[data-dm-row='r{row}'][data-dm-col='c{col}'] [contenteditable], "
                        f".dm-workspace-slide td[data-dm-row='r{row}'][data-dm-col='c{col}'][contenteditable]")


def clic_cellule_depuis_barre_masquee(page, row, col):
    """Clic réel sur une cellule alors que la barre est masquée (ouvre la fenêtre de report de 500 ms)."""
    clic_vide(page); selon_calcul(page, "départ sans cellule")
    b = cellule(page, row, col).bounding_box()
    page.mouse.click(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)


@pytest.mark.parametrize("touche", ["F2", "="], ids=["F2", "egal"])
@pytest.mark.parametrize("mode_calcul", [False, True], ids=["calcul-off", "calcul-on"])
def test_saisie_clavier_immediate_apres_clic(scene, mode_calcul, touche):
    page, pid = scene()
    calc(page, mode_calcul)
    avant = projet(page, pid)
    clic_cellule_depuis_barre_masquee(page, 1, 3)
    if touche == "F2":
        page.keyboard.press("F2")                                   # aucune attente entre le clic et la touche
        assert page.evaluate(FOCUS_CELLULE, ["r1", "c3"]), ("F2 immédiat : focus hors de l'éditeur de C1", etat(page))
        page.keyboard.press("Backspace"); page.keyboard.type("=1+2")
    else:
        page.keyboard.type("=1+2")                                  # « = » puis « 1+2 » sans pause
    assert page.evaluate(FOCUS_CELLULE, ["r1", "c3"]), "focus perdu pendant la frappe"
    expect(editeur(page, 1, 3)).to_have_text("=1+2")              # ni perte ni doublon
    expect(fx(page)).to_have_value("=1+2")                         # la barre reflète exactement la saisie
    visible(page, "saisie en cours (disposition stabilisée)")
    assert page.evaluate(FOCUS_CELLULE, ["r1", "c3"]), "focus perdu à l'apparition de la barre"
    expect(editeur(page, 1, 3)).to_have_text("=1+2")
    page.keyboard.press("Enter")
    expect(cellule(page, 1, 3)).to_have_text("3"); selon_calcul(page, "après Entrée", "C1")
    p = enregistrer(page, pid)
    assert c(p, 1, 3)["formula"]["expr"] == "=1+2" and c(p, 1, 3)["value"] == 3
    for r in (1, 2, 3):
        for k in (1, 2, 3):
            if (r, k) != (1, 3):
                assert c(p, r, k) == c(avant, r, k), ("cellule voisine modifiée", r, k)


@pytest.mark.parametrize("mode_calcul", [False, True], ids=["calcul-off", "calcul-on"])
def test_entree_et_echap_avant_expiration(scene, mode_calcul):
    page, pid = scene()
    calc(page, mode_calcul)
    avant = projet(page, pid)
    # Entrée immédiate ouvre l'édition de C2, saisie, Entrée valide : tout avant l'expiration de la fenêtre
    clic_cellule_depuis_barre_masquee(page, 2, 3)
    page.keyboard.press("Enter")
    assert page.evaluate(FOCUS_CELLULE, ["r2", "c3"]), "Entrée immédiate : focus hors de l'éditeur de C2"
    page.keyboard.press("Control+a"); page.keyboard.type("7"); page.keyboard.press("Enter")
    expect(cellule(page, 2, 3)).to_have_text("7"); selon_calcul(page, "Entrée avant expiration", "C2")
    # Échap pendant une édition ouverte immédiatement : rien n'est écrit
    clic_cellule_depuis_barre_masquee(page, 3, 3)
    page.keyboard.press("F2"); page.keyboard.type("99")
    assert page.evaluate(FOCUS_CELLULE, ["r3", "c3"])
    page.keyboard.press("Escape")
    expect(page.locator(".dm-workspace-slide [contenteditable]")).to_have_count(0)
    expect(cellule(page, 3, 3)).to_have_text("3")
    # Échap immédiat sur une cellule tout juste sélectionnée : désélection, barre masquée sans délai résiduel
    clic_cellule_depuis_barre_masquee(page, 1, 1)
    page.keyboard.press("Escape")
    selon_calcul(page, "Échap avant expiration")
    page.wait_for_timeout(700)
    selon_calcul(page, "aucune réapparition après l'expiration")
    p = enregistrer(page, pid)
    assert c(p, 2, 3)["value"] == 7 and c(p, 3, 3) == c(avant, 3, 3) and c(p, 1, 1) == c(avant, 1, 1)
    assert c(p, 3, 2) == c(avant, 3, 2) and c(p, 2, 2) == c(avant, 2, 2)


HOTE_SYNTHETIQUE = """([etape, calcOn]) => {
  // Composant RÉEL DeckMaker.formulaBar monté sur un hôte synthétique (contexte de cellule fabriqué), comme le contre-audit.
  const w = window;
  if (!w.__fxs) {
    const main = document.createElement('div'); main.style.cssText = 'position:fixed;left:0;top:0;width:400px;height:200px';
    const slide = document.createElement('div'); main.appendChild(slide); document.body.appendChild(main);
    const ctx = { elementId: 'tx', ref: { row: 'r1', col: 'c1' }, value: 1, persistent: true, formula: null, literalFormat: 'number',
      address: 'A1', selectionCount: 1, blocked: null, rows: [{ rowKey: 'r1', cells: { c1: { value: 1 } } }], columns: [{ columnKey: 'c1' }],
      cellStyles: {}, columnStyles: {}, source: null, trialShape: 'x', signature: 's1' };
    w.__fxs = { main, slide, ctx, current: null, applied: [], added: [], removed: [] };
  }
  const S = w.__fxs, P = EventTarget.prototype;
  const nom = t => t === w ? 'window' : t === document ? 'document' : t === S.main ? 'main' : t === S.slide ? 'slide' : 'autre';
  const tracer = cb => {   // enregistre les add/removeEventListener faits PENDANT cb (montage ou destruction)
    const a = P.addEventListener, r = P.removeEventListener;
    P.addEventListener = function (type, f, opt) { S.added.push([nom(this), type, f, !!(opt === true || (opt && opt.capture))]); return a.call(this, type, f, opt); };
    P.removeEventListener = function (type, f, opt) { S.removed.push([nom(this), type, f, !!(opt === true || (opt && opt.capture))]); return r.call(this, type, f, opt); };
    try { return cb(); } finally { P.addEventListener = a; P.removeEventListener = r; }
  };
  const bar = () => S.main.querySelector('.dm-fx'), input = () => S.main.querySelector('.dm-fx__input');
  const geste = () => {   // clic du pointeur qui SÉLECTIONNE la cellule ; P11-23 : seule une formule en cours (miroir « = ») affiche la barre
    S.main.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }));
    S.current = S.ctx; S.api.sync(); if (!calcOn) S.api.mirror('=1', 'A1');
    w.dispatchEvent(new PointerEvent('pointerup', { bubbles: true }));
  };
  const lire = () => ({ hidden: bar() ? bar().hidden : null, attente: !!(bar() && bar().hasAttribute('data-dm-fx-attente')),
    grille: S.main.classList.contains('dm-workspace-main--fx'), focus: !!input() && document.activeElement === input(),
    valeur: input() ? input().value : null, barres: S.main.querySelectorAll('.dm-fx').length });
  if (etape === 'monter') {
    S.current = null; S.applied = []; S.added = []; S.removed = [];
    S.api = tracer(() => DeckMaker.formulaBar.mount({ main: S.main, slide: S.slide, context: () => S.current,
      apply: (c, t) => { S.applied.push(t); return { ok: true }; }, calc: () => calcOn, focus() {}, preview() {}, navigate() {} }));
    return lire();
  }
  if (etape === 'begin') { if (document.activeElement && document.activeElement.blur) document.activeElement.blur(); S.api.mirror(null); S.current = null; S.api.sync(); geste(); const avant = lire(); S.api.mirror(null); const ok = S.api.begin(null); return { avant, ok, apres: lire() }; }
  if (etape === 'egal') { if (document.activeElement && document.activeElement.blur) document.activeElement.blur(); S.api.mirror(null); S.current = null; S.api.sync(); geste(); const avant = lire(); S.api.mirror(null); const ok = S.api.begin('='); return { avant, ok, apres: lire() }; }
  if (etape === 'lire') return { ...lire(), applied: S.applied.slice() };
  if (etape === 'detruire') {
    const b = bar(); S.api.mirror(null); S.current = null; S.api.sync(); geste(); const avant = lire();
    tracer(() => S.api.destroy());
    const cle = x => x[0] + '|' + x[1] + '|' + x[3];
    const restants = S.added.filter(a => !S.removed.some(r => cle(r) === cle(a) && r[2] === a[2])).map(cle);
    return { avant, apres: { ...lire(), connectee: b.isConnected, attente: b.hasAttribute('data-dm-fx-attente') }, ajoutes: S.added.map(cle), restants };
  }
  if (etape === 'apres_destruction') {
    S.main.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true })); w.dispatchEvent(new PointerEvent('pointerup', { bubbles: true }));
    w.dispatchEvent(new FocusEvent('blur'));
    return lire();
  }
}"""


@pytest.mark.parametrize("mode_calcul", [False, True], ids=["calcul-off", "calcul-on"])
def test_composant_reel_begin_focus_immediat(scene, mode_calcul):
    """Reproduction du contre-audit : composant formula-bar.js réel, contexte de cellule synthétique, begin() appelé
    immédiatement après le geste qui sélectionne la cellule (aucune attente)."""
    page, pid = scene()
    h = lambda etape: page.evaluate(HOTE_SYNTHETIQUE, [etape, mode_calcul])
    m = h("monter"); assert m["hidden"] is (not mode_calcul) and m["grille"] is mode_calcul, m   # P11-23 : Calcul ON → visible dès le montage
    # F2 (begin(null)) immédiat : la barre doit être affichée ET recevoir le focus tout de suite
    r = h("begin")
    assert r["avant"]["attente"] is (not mode_calcul) and r["avant"]["hidden"] is (not mode_calcul), ("OFF : la formule pendant le geste ouvre la fenêtre de report ; ON : barre déjà visible", r)
    assert r["ok"] is True and r["apres"]["hidden"] is False and r["apres"]["grille"] and not r["apres"]["attente"], r
    assert r["apres"]["focus"], ("F2 immédiat : focus hors de la barre", r)
    page.wait_for_timeout(600)
    e = h("lire"); assert e["focus"] and not e["hidden"] and not e["attente"], ("focus perdu après 550 ms", e)
    page.keyboard.press("Escape")
    # « = » puis « 1+2 » sans pause : la barre reçoit exactement « =1+2 », Entrée transmet une seule fois cette saisie
    r = h("egal")
    assert r["avant"]["attente"] is (not mode_calcul) and r["ok"] and r["apres"]["focus"] and not r["apres"]["hidden"], r
    page.keyboard.type("1+2")
    e = h("lire"); assert e["valeur"] == "=1+2", e
    page.keyboard.press("Enter")
    e = h("lire"); assert e["applied"] == ["=1+2"], e


def test_composant_reel_destroy_nettoyage(scene):
    """destroy() pendant un report en cours : écouteurs retirés, minuterie annulée, grille intacte, remontage propre."""
    page, pid = scene()
    h = lambda etape: page.evaluate(HOTE_SYNTHETIQUE, [etape, False])   # P11-23 : report d'affichage créé par une formule en Calcul OFF
    m = h("monter"); assert m["hidden"] is True and not m["grille"], m
    d = h("detruire")
    assert d["avant"]["attente"], d
    assert d["restants"] == [], ("écouteurs non retirés par destroy()", d)
    assert {"window|pointerup|true", "window|pointercancel|true", "window|blur|true", "window|keydown|true", "main|pointerdown|true"} <= set(d["ajoutes"]), d
    assert not d["apres"]["connectee"] and not d["apres"]["grille"] and not d["apres"]["attente"], d
    page.wait_for_timeout(700)
    e = h("apres_destruction"); assert not e["grille"] and e["barres"] == 0, ("modification résiduelle après destroy()", e)
    m = h("monter"); assert m["barres"] == 1 and m["hidden"] is True and not m["grille"], ("remontage", m)
    r = h("begin"); assert r["ok"] and r["apres"]["focus"] and not r["apres"]["hidden"], ("remontage : begin", r)
    d = h("detruire"); assert d["restants"] == [] and not d["apres"]["grille"], d
