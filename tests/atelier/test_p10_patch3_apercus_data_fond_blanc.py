"""Phase 10 — PATCH 3 : fond blanc permanent des aperçus graphiques de la sidebar Données (vraie application TRAME, Edge).

Référence : TASK « PHASE 10 — PATCH 3 — FOND BLANC PERMANENT DES APERÇUS GRAPHIQUES SIDEBAR DATA » (24/11/2026).
Chaque type du contrat (DeckMaker.contracts.CHART_TYPES, + combiné et demi-anneau, variantes de la fabrique du ruban) est
posé deux fois : « P » personnalisé (fond général, opacité, contour du cadre, fond / opacité / contour de la zone de
traçage) et « R » sans personnalisation, mêmes données. L'aperçu de P doit être IDENTIQUE à celui de R (formes, géométrie,
couleurs des séries / parts) et blanc au pixel, alors que le graphique de la slide garde toutes ses personnalisations.
Faux DataLoader des tests Phase 5 ; dossier de données temporaire ; aucune donnée réelle, aucun classeur Excel.
"""
from __future__ import annotations

import io
import json
import os
import re
from pathlib import Path

import pytest
from PIL import Image
from playwright.sync_api import Error as PlaywrightError

from test_phase5_sidebar_donnees import trame  # noqa: F401  (fixture : TRAME isolé + faux DataLoader)

CAPTURES = os.environ.get("PATCH3_CAPTURES")
BLANC = (255, 255, 255)

VIDE = """async () => (await (await fetch('api/projets', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({nom: 'Test PATCH 3 (fictif)', auteur: 'Test'})})).json()).projectId"""

# Personnalisations : couleurs hors palette des graphiques TRAME (aucune confusion possible avec une série)
PERSO = {
    "jaune": {"background": "#FFFF00", "backgroundOpacity": 0.6, "plot": "#7F7F7F", "plotOpacity": 0.5},
    "noir": {"background": "#000000", "backgroundOpacity": None, "plot": "#808080", "plotOpacity": None},
    "rouge": {"background": "#FF0000", "backgroundOpacity": None, "plot": "#0000FF", "plotOpacity": 0.3},
    "transparent": {"background": None, "backgroundOpacity": None, "plot": None, "plotOpacity": None},
}

CREER = """async ([pid, perso]) => {
  const U = DeckMaker.utils, O = DeckMaker.workspace.ops07, C = DeckMaker.contracts;
  const p = await (await fetch(TRAME_BASE_URL + '/api/projets/' + pid)).json();
  const types = C.CHART_TYPES.concat(['combo', 'halfDoughnut']);
  const sides = {top: true, right: true, bottom: true, left: true};
  function fabrique(type) {
    const e = U.createElement('chart');
    if (O.NEW_VARIANTS.indexOf(type) !== -1) O.newChart(e, type); else e.content.chartType = type;
    if (!['pie', 'doughnut'].includes(e.content.chartType) &&e.content.chartType !== 'scatter') {   // données identiques et déterministes
      e.content.xKind = 'category';
      e.content.series.forEach((s, i) => { s.cachedPoints = [10, 14, 12, 16].map((v, j) => ({x: 'T' + (j + 1), y: v - 3 * i})); });
      e.style.axisX = Object.assign({}, e.style.axisX, {format: {kind: 'text', decimals: 0, currency: null}});
    }
    return e;
  }
  const ids = {};
  types.forEach((type, i) => {
    ['P', 'R'].forEach((kind, k) => {
      const e = fabrique(type), n = 2 * i + k;
      e.name = kind + ' ' + type; e.style.title = e.name;
      e.layout = {x: 0.01 + 0.165 * (n % 6), y: 0.03 + 0.32 * Math.floor(n / 6), width: 0.15, height: 0.28, rotation: 0};
      if (kind === 'P') {
        if (perso.background) e.style.background = perso.background; else delete e.style.background;
        if (perso.backgroundOpacity !== null) e.style.backgroundOpacity = perso.backgroundOpacity;
        e.style.frameBorder = {enabled: true, sides: sides, widthPt: 6, dash: 'dashed', color: '#FF00FF'};
        e.style.plotArea = {frameBorder: {enabled: true, sides: sides, widthPt: 5, dash: 'solid', color: '#00FFFF'}};
        if (perso.plot) e.style.plotArea.background = perso.plot;
        if (perso.plotOpacity !== null) e.style.plotArea.opacity = perso.plotOpacity;
      }
      p.slides[0].elements.push(e); ids[e.name] = e.elementId;
    });
  });
  const r = await fetch(TRAME_BASE_URL + '/api/projets/' + p.projectId, {method: 'PUT', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
  if (!r.ok) throw new Error(await r.text());
  return {ids, types};
}"""

# Instance du Workspace (lecture seule : getProject / isDirty) capturée au montage, sans modifier l'application
CAPTURE_WS = """document.addEventListener('DOMContentLoaded', () => {
  const W = window.DeckMaker && DeckMaker.workspace;
  if (!W || !W.mount || W.__p3) return;
  const m = W.mount; W.__p3 = true;
  W.mount = function () { const ws = m.apply(this, arguments); window.__ws = ws; return ws; };
});"""

# Rendu réellement produit dans l'aperçu : formes visibles (géométrie + couleurs), fonds, contour de la zone de traçage
APERCU = """() => {
  const h = document.querySelector('.dm-cdp [data-preview]'), svg = h && h.querySelector('svg');
  if (!svg) return null;
  const A = ['d', 'x', 'y', 'width', 'height', 'cx', 'cy', 'r', 'points', 'x1', 'y1', 'x2', 'y2', 'fill', 'stroke', 'stroke-width',
             'fill-opacity', 'stroke-opacity', 'stroke-dasharray', 'opacity', 'transform'];
  const vis = n => getComputedStyle(n).display !== 'none';
  const formes = [...svg.querySelectorAll('rect,path,circle,line,polyline,polygon,ellipse')].filter(vis);
  const plot = svg.querySelector('[data-chart-part=plotArea]'), first = svg.firstElementChild;
  const couleurs = new Set();
  formes.forEach(n => ['fill', 'stroke'].forEach(a => { const v = n.getAttribute(a); if (v && v !== 'none') couleurs.add(v.toUpperCase()); }));
  const hr = h.getBoundingClientRect(), sr = svg.getBoundingClientRect();
  let parts = {}; try { parts = JSON.parse(svg.getAttribute('data-chart-parts') || '{}'); } catch (e) { parts = {}; }
  // coin intérieur de la zone de traçage, en px CSS relatifs au cadre de l'aperçu
  const pl = parts.plot ? [sr.left - hr.left + parts.plot[0] * sr.width + 4, sr.top - hr.top + parts.plot[1] * sr.height + 4] : null;
  return {formes: formes.map(n => n.tagName + '|' + A.map(a => n.getAttribute(a)).join('|')), couleurs: [...couleurs].sort(),
          fondCadre: getComputedStyle(h).backgroundColor, fondCarte: getComputedStyle(h.parentElement).backgroundColor,
          fondSvg: first && first.tagName.toLowerCase() === 'rect' && !first.hasAttribute('data-chart-part') ? first.getAttribute('fill') : null,
          plot: plot ? {fill: plot.getAttribute('fill'), stroke: plot.getAttribute('stroke'), opacite: plot.getAttribute('fill-opacity')} : null,
          coinPlot: pl, taille: [hr.width, hr.height]};
}"""

# Graphique de la slide (rendu réel du Workspace)
SLIDE = """eid => {
  const svg = document.querySelector(`.dm-workspace-slide [data-dm-element-id='${eid}'] svg.dm-workspace-chart`);
  const first = svg.firstElementChild, plot = svg.querySelector('[data-chart-part=plotArea]');
  const bg = first.tagName.toLowerCase() === 'rect' && !first.hasAttribute('data-chart-part') ? first : null;
  return {fond: bg && bg.getAttribute('fill'), opacite: bg && bg.getAttribute('fill-opacity'),
          plot: plot && {fill: plot.getAttribute('fill'), opacite: plot.getAttribute('fill-opacity'), stroke: plot.getAttribute('stroke'), largeur: plot.getAttribute('stroke-width')}};
}"""

ETAT = "() => ({projet: JSON.stringify(__ws.getProject()), sale: __ws.isDirty(), annuler: document.querySelector('[aria-label=Annuler]').disabled})"


@pytest.fixture
def app(navigateur, trame):  # noqa: F811
    contextes, erreurs = [], []

    def _ouvrir(perso="jaune", sombre=False, largeur=1600, hauteur=950):
        contexte = navigateur.new_context(viewport={"width": largeur, "height": hauteur}, device_scale_factor=1)
        contexte.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
        contexte.add_init_script(f"localStorage.setItem('trame-theme', '{'dark' if sombre else 'light'}')")
        contexte.add_init_script("window.TRAME_PARIS_TODAY = '2026-08-31'")
        contexte.add_init_script(CAPTURE_WS)
        page = contexte.new_page()
        page.on("pageerror", lambda e: erreurs.append(str(e)))
        page.goto(f"{trame}/donnees")
        page.wait_for_function("window.DeckMaker && DeckMaker.utils")
        pid = page.evaluate(VIDE)
        page.goto(f"{trame}/projets/{pid}")
        page.wait_for_selector(".dm-workspace-slide")
        res = page.evaluate(CREER, [pid, PERSO[perso]])
        page.reload()
        page.wait_for_selector(".dm-workspace-slide [data-dm-element-id] svg.dm-workspace-chart")
        page.wait_for_function("() => window.__ws && typeof __ws.getProject === 'function'")
        contextes.append(contexte)
        return page, pid, res["ids"], res["types"]

    yield _ouvrir
    for c in contextes:
        c.close()
    assert not erreurs, f"Erreurs JavaScript : {erreurs}"


def noeud(page, eid):
    return page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}']")


def ouvrir_donnees(page, eid):
    noeud(page, eid).click()
    for _ in range(4):
        noeud(page, eid).click(button="right")
        page.locator(".dm-workspace-menu:not([aria-hidden=true]) .dm-workspace-menu__label").filter(has_text=re.compile(r"^Ouvrir Données$")).click()
        page.wait_for_selector(".dm-cdp[data-step=grid] [data-preview] svg")
        # fin de l'animation d'ouverture du panneau : cadre de l'aperçu stable (deux relevés identiques)
        page.wait_for_function("() => { const h = document.querySelector('.dm-cdp [data-preview]'); if (!h) return false; const s = h.clientWidth + 'x' + h.clientHeight;"
                               " const ok = s === window.__p3s; window.__p3s = s; return ok; }", polling=200)
        # aperçu dessiné pendant l'animation (redessin seulement au-delà de 2 px de largeur, comportement existant) : on rouvre
        if page.evaluate("() => { const h = document.querySelector('.dm-cdp [data-preview]'); return h.getAttribute('data-preview-size') === h.clientWidth + 'x' + h.clientHeight; }"):
            break
    return page.evaluate(APERCU)


def pixels(page):
    """Capture stable du cadre de l'aperçu (deux captures consécutives identiques : aucun fondu d'affichage en cours)."""
    avant = png = None
    for _ in range(10):
        try:
            png = page.locator(".dm-cdp [data-preview]").screenshot(animations="disabled", timeout=5000)
        except PlaywrightError:   # panneau re-rendu pendant la capture (catalogue chargé en arrière-plan) : nouvelle capture
            page.wait_for_timeout(150)
            continue
        if png == avant:
            break
        avant = png
        page.wait_for_timeout(150)
    return Image.open(io.BytesIO(png)).convert("RGB")


def meme_image(a, b):
    """Mêmes dimensions ; anticrénelage toléré (positionnement sous-pixel) : au plus 0,1 % des pixels écartés de plus de
    8 niveaux et même nombre de pixels blancs à 0,1 % près. Un fond contaminé touche des dizaines de milliers de pixels."""
    if a.size != b.size:
        return False
    pa, pb = list(a.getdata()), list(b.getdata())
    ecarts = sum(1 for p, q in zip(pa, pb) if max(abs(x - y) for x, y in zip(p, q)) > 8)
    blancs = abs(sum(p == BLANC for p in pa) - sum(p == BLANC for p in pb))
    ok = ecarts <= 0.001 * len(pa) and blancs <= 0.001 * len(pa)
    if not ok and CAPTURES:   # diagnostic : images et zone d'écart conservées
        from PIL import ImageChops
        Path(CAPTURES).mkdir(parents=True, exist_ok=True)
        a.save(Path(CAPTURES) / "ecart-personnalise.png")
        b.save(Path(CAPTURES) / "ecart-reference.png")
        journal("ecart pixel", {"zone": ImageChops.difference(a, b).getbbox()})
    return ok


def capture(page, nom, cible=None):
    if not CAPTURES:
        return
    dossier = Path(CAPTURES)
    dossier.mkdir(parents=True, exist_ok=True)
    (cible or page).screenshot(path=str(dossier / f"{nom}.png"), animations="disabled")


def journal(nom, donnees):
    if CAPTURES:
        Path(CAPTURES).mkdir(parents=True, exist_ok=True)
        with open(Path(CAPTURES) / "mesures.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"cas": nom, **donnees}, ensure_ascii=False) + "\n")


def verifier_blanc(page, a, nom):
    """Fond blanc RÉELLEMENT rendu : cadre #FFFFFF, aucun fond / contour de zone dans le SVG, pixels blancs mesurés."""
    assert a, nom
    assert a["fondCadre"] == "rgb(255, 255, 255)", (nom, a["fondCadre"])
    assert a["fondSvg"] is None, (nom, a["fondSvg"])
    assert a["plot"] is None or (a["plot"]["fill"] == "none" and a["plot"]["stroke"] is None and a["plot"]["opacite"] is None), (nom, a["plot"])
    img = pixels(page)
    w, h = img.size
    coins = [(2, 2), (w - 3, 2), (2, h - 3), (w - 3, h - 3)]
    if a["coinPlot"]:
        coins.append((int(a["coinPlot"][0]), int(a["coinPlot"][1])))
    valeurs = [img.getpixel(c) for c in coins]
    assert all(v == BLANC for v in valeurs), (nom, list(zip(coins, valeurs)))
    return img


def test_apercu_blanc_identique_a_la_reference_pour_chaque_type(app):
    """A + B : reproduction (échoue sur V107) puis correction, pour chaque type du contrat + combiné + demi-anneau."""
    page, pid, ids, types = app("jaune")
    assert types[:7] == page.evaluate("DeckMaker.contracts.CHART_TYPES")
    palette = set(page.evaluate("DeckMaker.contracts.CHART_PALETTE.map(c => c.toUpperCase())"))
    avant = page.evaluate(ETAT)
    for t in types:
        per = ouvrir_donnees(page, ids["P " + t])
        capture(page, f"clair-{t}", page.locator(".dm-cdp-preview"))
        journal(f"releve {t}", {"personnalise": per, "slide": page.evaluate(SLIDE, ids["P " + t])})   # relevé brut, avant toute assertion
        ref = ouvrir_donnees(page, ids["R " + t])
        img_ref = verifier_blanc(page, ref, "R " + t)
        per = ouvrir_donnees(page, ids["P " + t])
        journal(f"type {t}", {"reference": ref, "personnalise": per})
        img_per = verifier_blanc(page, per, "P " + t)
        # mêmes formes, même géométrie, mêmes couleurs de séries / parts : seules les zones diffèrent sur la slide
        assert per["formes"] == ref["formes"], t
        assert per["couleurs"] == ref["couleurs"] and set(per["couleurs"]) - {"#FFFFFF"} <= palette, (t, per["couleurs"])   # blanc = séparateurs des parts (existant)
        assert not ({"#FFFF00", "#7F7F7F", "#FF00FF", "#00FFFF"} & set(per["couleurs"])), t
        assert meme_image(img_per, img_ref), f"{t} : aperçu personnalisé différent de la référence au pixel"
        # graphique de la slide : toutes les personnalisations sont conservées
        s = page.evaluate(SLIDE, ids["P " + t])
        assert (s["fond"], s["opacite"]) == ("#FFFF00", "0.6"), (t, s)
        if t != "halfDoughnut":   # D9-C : zone de traçage en sommeil pour le demi-anneau (comportement existant)
            assert s["plot"] == {"fill": "#7F7F7F", "opacite": "0.5", "stroke": "#00FFFF", "largeur": "5"}, (t, s)
    # F : aucune mutation du modèle, aucune modification non enregistrée, aucune entrée d'historique
    sidebar_close(page)
    assert page.evaluate(ETAT) == avant
    capture(page, "apres-clair-slide-complete")


def sidebar_close(page):
    page.locator(".dm-cdp .dm-tdp-close").click()
    page.wait_for_selector(".dm-cdp", state="detached")


@pytest.mark.parametrize("perso", ["noir", "rouge", "transparent"])
def test_variantes_de_fond_opacite_et_contour(app, perso):
    """C : fond noir / rouge / transparent, opacités partielles, contours épais : aperçu blanc et identique à la référence."""
    page, pid, ids, types = app(perso)
    for t in ["column", "line", "pie", "scatter"]:
        ref = ouvrir_donnees(page, ids["R " + t])
        img_ref = verifier_blanc(page, ref, "R " + t)
        per = ouvrir_donnees(page, ids["P " + t])
        img_per = verifier_blanc(page, per, f"P {t} {perso}")
        assert per["formes"] == ref["formes"] and meme_image(img_per, img_ref), (perso, t)
        journal(f"variante {perso} {t}", {"personnalise": per})
    capture(page, f"variante-{perso}", page.locator(".dm-cdp-preview"))
    p = PERSO[perso]
    s = page.evaluate(SLIDE, ids["P column"])
    assert s["fond"] == p["background"] and s["plot"]["fill"] == (p["plot"] or "none") and s["plot"]["stroke"] == "#00FFFF"


def test_theme_sombre_apercu_blanc_sidebar_inchangee(app):
    """D : thème sombre de TRAME : aperçu blanc, carte et sidebar gardent leurs couleurs sombres."""
    page, pid, ids, types = app("jaune", sombre=True)
    assert page.evaluate("document.documentElement.getAttribute('data-theme')") == "dark"
    avant = page.evaluate(ETAT)
    for t in types:
        per = ouvrir_donnees(page, ids["P " + t])
        capture(page, f"sombre-{t}", page.locator(".dm-cdp-preview"))
        journal(f"sombre {t}", {"personnalise": per})   # relevé brut, avant toute assertion
        verifier_blanc(page, per, "sombre P " + t)
        assert per["fondCarte"] != "rgb(255, 255, 255)", per["fondCarte"]       # fond général de la sidebar non modifié
    capture(page, "sombre-slide-complete")
    sidebar_close(page)
    assert page.evaluate(ETAT) == avant


def test_editeur_de_themes_et_moteur_non_contamines(app):
    """G : l'aperçu de l'éditeur de thèmes et le moteur de la slide conservent fonds, opacités et contours."""
    page, pid, ids, types = app("jaune")
    ouvrir_donnees(page, ids["P column"])
    r = page.evaluate("""() => {
      const st = {background: '#FFFF00', backgroundOpacity: 0.6, plotArea: {background: '#7F7F7F', opacity: 0.5,
                  frameBorder: {enabled: true, sides: {top: true, right: true, bottom: true, left: true}, widthPt: 5, dash: 'solid', color: '#00FFFF'}}};
      const d = document.createElement('div');
      DeckMaker.workspace.charts.render(d, DeckMaker.workspace.themeCharts.previewElement('column', st, false));
      const svg = d.firstChild, plot = svg.querySelector('[data-chart-part=plotArea]');
      return [svg.firstElementChild.getAttribute('fill'), plot.getAttribute('fill'), plot.getAttribute('stroke')];
    }""")
    assert r == ["#FFFF00", "#7F7F7F", "#00FFFF"]


def test_transitions_undo_redo_sauvegarde_f5(app):
    """E : changement de graphique, fond réel modifié, couleur de série, données, type, Undo/Redo, sauvegarde et F5."""
    page, pid, ids, types = app("jaune")
    eid = ids["P column"]
    a = ouvrir_donnees(page, eid)
    verifier_blanc(page, a, "ouverture")
    n_couleurs = len(a["couleurs"])
    # autre graphique puis retour
    verifier_blanc(page, ouvrir_donnees(page, ids["P pie"]), "autre graphique")
    verifier_blanc(page, ouvrir_donnees(page, eid), "retour")
    # fond du graphique réel modifié (Accueil › Remplissage) : désélection puis 1er clic = graphique entier
    page.locator(".dm-workspace-slide").click(position={"x": 5, "y": 5})
    noeud(page, eid).click()
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator('[aria-label="Remplissage : choisir une couleur"]').first.click()
    page.locator(".dm-palette .dm-palette__sw").nth(3).click()
    fond = page.evaluate(SLIDE, eid)["fond"]
    assert fond and fond != "#FFFF00"
    verifier_blanc(page, ouvrir_donnees(page, eid), "fond réel modifié")
    # couleur d'une série (composant série du graphique réel, puis Remplissage)
    serie = noeud(page, eid).locator("svg.dm-workspace-chart rect[fill='#2A78D6']").first
    page.locator(".dm-workspace-slide").click(position={"x": 5, "y": 5})
    noeud(page, eid).click()
    page.mouse.click(*page.evaluate("""el => { const r = el.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }""", serie.element_handle()))
    page.locator('[aria-label="Remplissage : choisir une couleur"]').first.click()
    pastille = page.locator(".dm-palette .dm-palette__sw").nth(6)
    nouvelle = pastille.get_attribute("data-color").upper()
    assert nouvelle != "#2A78D6"
    pastille.click()
    a = ouvrir_donnees(page, eid)
    verifier_blanc(page, a, "couleur de série")
    assert nouvelle in a["couleurs"] and "#2A78D6" not in a["couleurs"], (nouvelle, a["couleurs"])   # la série recolorée est suivie, pas recolorée par l'aperçu
    # données : ajout d'une série (opération de la sidebar)
    nb = "id => __ws.getProject().slides[0].elements.find(e => e.elementId === id).content.series.length"
    n_series = page.evaluate(nb, eid)
    page.locator(".dm-cdp [data-act=add]").click()
    assert page.evaluate(nb, eid) == n_series + 1
    a = page.evaluate(APERCU)
    verifier_blanc(page, a, "série ajoutée")   # série insérée sans points : aucune forme, couleurs existantes intactes
    assert len(a["couleurs"]) == n_couleurs, a["couleurs"]
    # type : Modifier le type › Courbes
    page.locator(".dm-workspace-slide").click(position={"x": 5, "y": 5})
    noeud(page, eid).click()
    page.get_by_role("tab", name="Création de graphique").click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Modifier le type").click()
    page.get_by_role("dialog", name="Modifier le type de graphique").locator(".dm-workspace-gallery__tile[aria-label*='ourbe']:not([disabled])").first.click()
    assert page.evaluate("id => __ws.getProject().slides[0].elements.find(e => e.elementId === id).content.chartType", eid) == "line"
    a = ouvrir_donnees(page, eid)
    verifier_blanc(page, a, "type modifié")
    assert any(f.startswith("path|") for f in a["formes"])
    # Undo / Redo
    page.locator(".dm-workspace-slide").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+z")
    verifier_blanc(page, ouvrir_donnees(page, eid), "undo")
    page.locator(".dm-workspace-slide").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+y")
    verifier_blanc(page, ouvrir_donnees(page, eid), "redo")
    # sauvegarde puis F5 : personnalisations du graphique réel persistées, aperçu blanc
    page.keyboard.press("Escape")
    page.locator(".dm-workspace-slide").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+s")
    page.wait_for_function("() => /Enregistré/.test(document.querySelector('.dm-workspace-savestate')?.textContent || '')")
    projet = page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)
    el = next(e for e in projet["slides"][0]["elements"] if e["elementId"] == eid)
    assert el["style"]["background"] == fond and el["style"]["plotArea"]["background"] == "#7F7F7F"
    assert el["style"]["plotArea"]["frameBorder"]["color"] == "#00FFFF" and el["style"]["frameBorder"]["color"] == "#FF00FF"
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{eid}'] svg.dm-workspace-chart")
    page.wait_for_function("() => window.__ws && typeof __ws.getProject === 'function'")
    avant = page.evaluate(ETAT)
    verifier_blanc(page, ouvrir_donnees(page, eid), "après F5")
    capture(page, "apres-f5", page.locator(".dm-cdp-preview"))
    assert page.evaluate(SLIDE, eid)["fond"] == fond
    sidebar_close(page)
    assert page.evaluate(ETAT) == avant
