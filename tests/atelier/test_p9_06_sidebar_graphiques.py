"""Phase 9 (P9-06) — page principale de la sidebar Données des graphiques, dans la vraie application TRAME (Edge).

Référence : docs/9 - PHASE 9.md, BUG FEATURES N°2 (POC « 11 - TRAME PHASE 8 SIDE BARRE GRAPHIQUE.html » corrigé :
aperçu sans quadrillage, axes, légende ni titre, agrandi, aux vraies couleurs) ; arbitrages du 12/11 (onglets
DONNÉES / PERSONNALISER masqués ; parts reliées des secteurs / anneaux comptées et référencées).
DataLoader factice des tests Phase 5 (données calculables) ; dossier de données temporaire : le vrai data/ n'est jamais lu.
"""
from __future__ import annotations

import re

import pytest

from test_phase5_sidebar_donnees import trame  # noqa: F401  (fixture : TRAME + faux DataLoader)

VIDE = """async () => (await (await fetch('api/projets', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({nom: 'Test P9-06 (fictif)', auteur: 'Test'})})).json()).projectId"""

# Graphiques de chaque type (fabrique du ruban Insertion) ; combiné : série 2 reliée à ZZF02 XX (fins de mois réelles du faux
# DataLoader) ; secteurs : part A reliée à ZZF03 XX ; un tableau dont une cellule est reliée (comparaison).
CREER = """async (pid) => {
  const U = DeckMaker.utils, O = DeckMaker.workspace.ops07;
  const p = await (await fetch(TRAME_BASE_URL + '/api/projets/' + pid)).json();
  p.reportingDate = '2026-08-31';
  const ids = {};
  function fdm(rang, n) {
    const out = [];
    for (let k = n - 1; k >= 0; k--) {
      const d = new Date(Date.UTC(2026, 8 - k, 0, 12));
      while (d.getUTCDay() === 0 || d.getUTCDay() === 6) d.setUTCDate(d.getUTCDate() - 1);
      out.push({x: d.toISOString().slice(0, 10), y: Math.round((100 * rang + d.getUTCMonth() + 1 + d.getUTCDate() / 100) * 100) / 100});
    }
    return out;
  }
  const types = [['Combiné', 'combo'], ['Colonnes', 'column'], ['Barres', 'bar'], ['Courbes', 'line'], ['Aires', 'area'],
                 ['Secteurs', 'pie'], ['Anneau', 'doughnut'], ['Nuage', 'scatter']];
  types.forEach(([nom, type], i) => {
    const e = U.createElement('chart');
    e.content.chartType = type === 'combo' ? 'column' : type; e.name = nom; e.style.title = nom;
    if (O.NEW_VARIANTS.indexOf(type) !== -1) O.newChart(e, type);
    if (type === 'bar') { e.content.xKind = 'category'; e.content.series[0].cachedPoints = [{x:'A',y:4.2},{x:'B',y:2.8},{x:'C',y:-1.1},{x:'D',y:1.9}]; }
    e.layout = {x: 0.02 + 0.25 * (i % 4), y: 0.04 + 0.32 * Math.floor(i / 4), width: 0.22, height: 0.28, rotation: 0};
    p.slides[0].elements.push(e); ids[nom] = e.elementId;
  });
  const combo = p.slides[0].elements[0], s1 = combo.content.series[0], s2 = combo.content.series[1];
  Object.assign(combo.bindings.find(b => b.bindingId === s2.bindingId), {seriesId: 'fixture_fonds|ZZF02 XX|NAV', universeId: 'fixture_fonds', label: 'ZZF02 XX · NAV'});
  combo.content.xKind = 'date'; combo.style.axisX.format = Object.assign({}, combo.style.axisX.format, {kind: 'date'});
  s1.cachedPoints = fdm(1, 6); s2.cachedPoints = fdm(2, 6);
  const pie = p.slides[0].elements[5];
  Object.assign(pie.bindings.find(b => b.bindingId === pie.content.slices[0].bindingId), {seriesId: 'fixture_fonds|ZZF03 XX|NAV', universeId: 'fixture_fonds', label: 'ZZF03 XX · NAV'});
  const tb = U.createElement('table'); tb.name = 'Tableau'; tb.layout = {x: 0.05, y: 0.7, width: 0.4, height: 0.25, rotation: 0};
  tb.bindings = [{bindingId: 'binding-cel', role: 'cell', label: 'ZZF03 XX · NAV', seriesId: 'fixture_fonds|ZZF03 XX|NAV', universeId: 'fixture_fonds', dateRule: {kind: 'report'}}];
  tb.content.rows[0].cells.c2 = {value: 308.31, bindingId: 'binding-cel'};
  p.slides[0].elements.push(tb); ids['Tableau'] = tb.elementId;
  const r = await fetch(TRAME_BASE_URL + '/api/projets/' + p.projectId, {method: 'PUT', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
  if (!r.ok) throw new Error(await r.text());
  return ids;
}"""


@pytest.fixture
def app(navigateur, trame):  # noqa: F811
    contextes, erreurs = [], []

    def _ouvrir(largeur=1600, hauteur=950):
        contexte = navigateur.new_context(viewport={"width": largeur, "height": hauteur})
        contexte.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
        contexte.add_init_script("window.TRAME_PARIS_TODAY = '2026-08-31'")   # P10-26 (D3) : ancre PIT Paris déterministe = fin des données synthétiques
        page = contexte.new_page()
        page.on("pageerror", lambda e: erreurs.append(str(e)))
        page.goto(f"{trame}/donnees")
        page.wait_for_function("window.DeckMaker && DeckMaker.utils")
        pid = page.evaluate(VIDE)
        page.goto(f"{trame}/projets/{pid}")
        page.wait_for_selector(".dm-workspace-slide")
        ids = page.evaluate(CREER, pid)
        page.reload()
        page.wait_for_selector(f"[data-dm-element-id='{ids['Combiné']}']")
        # le catalogue (métadonnées des références) est chargé
        page.wait_for_function("DeckMaker && document.querySelector('.dm-workspace-root')")
        contextes.append(contexte)
        return page, pid, ids

    yield _ouvrir
    for c in contextes:
        c.close()
    assert not erreurs, f"Erreurs JavaScript : {erreurs}"


def element(page, eid):
    return page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}']")


def ouvrir_donnees(page, eid):
    element(page, eid).click()
    element(page, eid).click(button="right")
    page.locator(".dm-workspace-menu:not([aria-hidden=true]) .dm-workspace-menu__label").filter(has_text=re.compile(r"^Ouvrir Données$")).click()
    page.wait_for_selector(".dm-cdp[data-step=grid]")


def sidebar(page):
    return page.locator(".dm-cdp")


def compteurs(page):
    return (sidebar(page).locator("[data-count=linked]").inner_text(), sidebar(page).locator("[data-count=unlinked]").inner_text())


def references(page):
    return sidebar(page).locator("[data-refs] span").all_inner_texts()


APERCU = """() => {
  const h = document.querySelector('.dm-cdp [data-preview]'), svg = h && h.querySelector('svg');
  if (!svg) return null;
  const visibles = sel => [...svg.querySelectorAll(sel)].filter(n => getComputedStyle(n).display !== 'none').length;
  const formes = [...svg.querySelectorAll('rect,path,circle')].filter(n => getComputedStyle(n).display !== 'none' && n.getBBox().width * n.getBBox().height > 0);
  let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
  formes.forEach(n => { const b = n.getBoundingClientRect(); x0 = Math.min(x0, b.left); y0 = Math.min(y0, b.top); x1 = Math.max(x1, b.right); y1 = Math.max(y1, b.bottom); });
  const cadre = h.getBoundingClientRect();
  const couleurs = [...new Set(formes.map(n => (n.getAttribute('fill') !== 'none' && n.getAttribute('fill')) || n.getAttribute('stroke')).filter(Boolean).map(c => c.toUpperCase()))];
  return {axes: visibles('.dm-workspace-chart__axis'), grille: visibles('.dm-workspace-chart__grid'), libelles: visibles('.dm-workspace-chart__label'),
          titres: visibles('.dm-workspace-chart__title'), legende: svg.querySelectorAll('.dm-workspace-chart__legend').length,
          textes: [...svg.querySelectorAll('text')].filter(n => getComputedStyle(n).display !== 'none').length,
          largeur: (x1 - x0) / cadre.width, hauteur: (y1 - y0) / cadre.height, couleurs};
}"""


def test_page_principale_onglets_masques_et_apercu_sans_decor(app):
    page, pid, ids = app()
    ouvrir_donnees(page, ids["Combiné"])
    # arbitrage Q2 : en-tête propre (Fermer l'onglet, Grille / Catalogue / Dates), onglets DONNÉES / PERSONNALISER masqués
    assert page.locator(".dm-workspace-panel__head").is_hidden()
    assert sidebar(page).get_attribute("data-context") == "chart"
    assert sidebar(page).locator(".dm-tdp-step").all_text_contents() == ["1Grille", "2Catalogue", "3Dates"]
    assert sidebar(page).locator(".dm-tdp-close").inner_text() == "Fermer l’onglet"
    assert sidebar(page).locator(".dm-tdp-title").input_value() == "Combiné"
    assert sidebar(page).locator(".dm-cdp-sub").inner_text() == "Slide 1 · Élément 1 · 6 catégories · 2 séries"
    palette = page.evaluate("DeckMaker.contracts.CHART_PALETTE.map(c => c.toUpperCase())")
    for nom in ["Combiné", "Colonnes", "Barres", "Courbes", "Aires", "Secteurs", "Anneau", "Nuage"]:
        ouvrir_donnees(page, ids[nom])
        a = page.evaluate(APERCU)
        assert a, nom
        # BUG FEATURES N°2 : ni quadrillage, ni axes, ni légende, ni titre, ni libellé ; graphique agrandi dans son cadre
        assert (a["axes"], a["grille"], a["libelles"], a["titres"], a["legende"], a["textes"]) == (0, 0, 0, 0, 0, 0), (nom, a)
        assert a["largeur"] > 0.85 or a["hauteur"] > 0.85, (nom, a)
        # vraie palette des graphiques TRAME (celle de la slide), jamais le bleu nuit du POC
        assert set(a["couleurs"]) - {"#FFFFFF"} <= set(palette), (nom, a["couleurs"])
    # le graphique de la slide garde son titre, ses axes et sa légende (le moteur de rendu n'est pas modifié)
    slide = element(page, ids["Combiné"])
    assert slide.locator(".dm-workspace-chart__title").count() == 1
    assert slide.locator(".dm-workspace-chart__axis").count() >= 1 and slide.locator(".dm-workspace-chart__legend").count() == 1


def test_compteurs_references_delier_undo_redo_et_f5(app):
    page, pid, ids = app()
    ouvrir_donnees(page, ids["Combiné"])
    assert compteurs(page) == ("1 reliée", "1 non reliée")
    page.wait_for_function("() => document.querySelector('.dm-cdp [data-refs]')?.textContent.includes('Fonds fictif 02')")
    assert references(page) == ["Fonds fictif 02 · NAV"]
    assert sidebar(page).locator("[data-pick]").nth(1).inner_text().splitlines()[1].startswith("ZZF02 XX · NAV · courbes")
    # Délier (après confirmation) : une opération, valeurs conservées
    sidebar(page).locator(".dm-cdp-choice").nth(1).click()
    sidebar(page).locator("[data-act=ask-unlink]").click()
    sidebar(page).locator("[data-act=unlink]").click()
    assert compteurs(page) == ("0 reliée", "2 non reliées")
    assert sidebar(page).locator("[data-refs]").count() == 0
    page.locator(".dm-workspace-slide").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+z")
    ouvrir_donnees(page, ids["Combiné"])
    assert compteurs(page) == ("1 reliée", "1 non reliée")
    page.locator(".dm-workspace-slide").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+y")
    ouvrir_donnees(page, ids["Combiné"])
    assert compteurs(page) == ("0 reliée", "2 non reliées")
    # ajout d'une série (même opération que le ruban) puis sauvegarde et F5
    sidebar(page).locator("[data-act=add]").click()
    assert compteurs(page) == ("0 reliée", "3 non reliées")
    assert sidebar(page).locator(".dm-cdp-sub").inner_text().endswith("3 séries")
    page.keyboard.press("Escape")
    page.locator(".dm-workspace-slide").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+s")
    page.wait_for_function("() => /Enregistré/.test(document.querySelector('.dm-workspace-savestate')?.textContent || '')")
    projet = page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)
    combo = next(e for e in projet["slides"][0]["elements"] if e["elementId"] == ids["Combiné"])
    assert len(combo["content"]["series"]) == 3 and all(not b["seriesId"] for b in combo["bindings"])
    assert combo["content"]["series"][1]["cachedPoints"][-1] == {"x": "2026-08-31", "y": 208.31}   # valeurs conservées au délier
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{ids['Combiné']}']")
    ouvrir_donnees(page, ids["Combiné"])
    assert compteurs(page) == ("0 reliée", "3 non reliées")


def test_parts_reliees_changement_de_graphique_et_tableau_inchange(app):
    page, pid, ids = app()
    ouvrir_donnees(page, ids["Secteurs"])
    # arbitrage Q3 : part reliée comptée et référencée
    assert compteurs(page) == ("1 reliée", "2 non reliées")
    page.wait_for_function("() => document.querySelector('.dm-cdp [data-refs]')?.textContent.includes('Fonds fictif 03')")
    assert references(page) == ["Fonds fictif 03 · NAV"]
    assert sidebar(page).locator(".dm-cdp-sub").inner_text() == "Slide 1 · Élément 6 · 3 parts"
    # changement de graphique : en-tête, compteurs et séries suivent
    ouvrir_donnees(page, ids["Nuage"])
    assert sidebar(page).locator(".dm-tdp-title").input_value() == "Nuage"
    assert compteurs(page) == ("0 reliée", "2 non reliées")                      # séries Y et X du nuage
    # sélection d'une série par clic dans l'aperçu (forme de la couleur de la série)
    ouvrir_donnees(page, ids["Combiné"])
    page.evaluate("""() => { const l = [...document.querySelectorAll('.dm-cdp [data-preview] path')].find(n => n.getAttribute('fill') === 'none');
      l.dispatchEvent(new MouseEvent('click', {bubbles: true})); }""")   # la courbe (série 2)
    assert "is-selected" in sidebar(page).locator(".dm-cdp-choice").nth(1).get_attribute("class")
    # mini-grille repliée par défaut, puis valeurs réelles
    assert sidebar(page).locator(".dm-cdp-values").count() == 0
    sidebar(page).locator("[data-act=fold]").click()
    assert sidebar(page).locator(".dm-cdp-values tbody tr").nth(1).locator("td").last.inner_text() == "208,31"
    # recherche de série
    sidebar(page).locator("[data-input=series-search]").fill("zzf02")
    assert sidebar(page).locator(".dm-cdp-choice").count() == 1
    # tableau : sidebar des tableaux inchangée
    page.locator(f".dm-workspace-slide [data-dm-element-id='{ids['Tableau']}']").click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Données", exact=True).click()
    page.wait_for_selector(".dm-tdp[data-context=table][data-step=grid]")
    assert page.locator(".dm-cdp").count() == 0
    assert page.locator(".dm-tdp .dm-tdp-matrix").count() == 1


@pytest.mark.parametrize("largeur,hauteur", [(1280, 720), (1920, 1080)])
def test_dimensions_sans_debordement(app, largeur, hauteur):
    page, pid, ids = app(largeur, hauteur)
    ouvrir_donnees(page, ids["Combiné"])
    # mesure après l'animation d'ouverture du panneau (largeur de 0 à la largeur finale, commune à tous les panneaux)
    page.wait_for_function("() => { const p = document.querySelector('.dm-workspace-panel'); const w = Math.round(p.getBoundingClientRect().width);"
                           " const ok = w === window.__largeurPanneau; window.__largeurPanneau = w; return ok && w > 300; }", polling=150)
    assert page.evaluate("() => { const b = document.querySelector('.dm-cdp .dm-tdp-body'); return b.scrollWidth <= b.clientWidth + 1; }")
    a = page.evaluate(APERCU)
    assert a["largeur"] > 0.85 or a["hauteur"] > 0.85
