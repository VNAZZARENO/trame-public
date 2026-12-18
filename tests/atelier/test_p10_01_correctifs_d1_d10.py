"""P10-03 / P10-04 / P10-05 — correctifs D1 à D10 du contre-audit, dans le véritable Workspace (Playwright, serveur local).

Assertions sur le rendu réel (boîtes SVG du texte, ordre des couches, géométrie), le modèle et l'historique — jamais sur
une capture seule. Données synthétiques uniquement.
"""
import json

from playwright.sync_api import expect

from test_p5_batch3_clipboard import app, trame, save  # noqa: F401
from test_p10_01_composants_graphiques import (creer, graphe, noeud, parts, point, cliquer, glisser, element, selection_part,
                                               accueil, libre_plot, sur, couleur)

UNDO = '[data-ref="btnUndo"]'


def modifier_el(page, pid, eid, js):
    """Modifie l'élément eid du projet enregistré (fragment JS sur e), puis recharge le Workspace."""
    page.evaluate("""async ([id, eid, js]) => {
      const p = await (await fetch('api/projets/' + id)).json();
      const e = p.slides.flatMap(s => s.elements).find(x => x.elementId === eid);
      new Function('e', 'p', js)(e, p);
      const r = await fetch('api/projets/' + id, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ projet: p, auteur: 'Test', base: p.trame.revision }) });
      if (!r.ok) throw Error(await r.text()); }""", [pid, eid, js])
    page.reload()
    page.wait_for_selector(f'.dm-workspace-slide [data-dm-element-id="{eid}"] svg')


def boites(page, eid, selecteur):
    """Boîtes (repère du viewBox, pt) des textes visés + taille W, H du graphique."""
    return noeud(page, eid).locator('svg.dm-workspace-chart').evaluate("""(svg, sel) => {
      const vb = svg.viewBox.baseVal, out = [];
      svg.querySelectorAll(sel).forEach(t => { const b = t.getBBox(), m = t.getCTM(), s = svg.getCTM().inverse().multiply(m);
        const pts = [[b.x, b.y], [b.x + b.width, b.y], [b.x, b.y + b.height], [b.x + b.width, b.y + b.height]].map(q => { const p = svg.createSVGPoint(); p.x = q[0]; p.y = q[1]; return p.matrixTransform(s); });
        out.push([Math.min(...pts.map(p => p.x)), Math.min(...pts.map(p => p.y)), Math.max(...pts.map(p => p.x)), Math.max(...pts.map(p => p.y))]); });
      return { W: vb.width, H: vb.height, boites: out }; }""", selecteur)


def dedans(b, W, H, tol=0.6):
    return all(-tol <= x0 and -tol <= y0 and x1 <= W + tol and y1 <= H + tol for x0, y0, x1, y1 in b)


def series_n(n, longue=False):
    nom = 'Fonds au nom vraiment très long numéro ' if longue else 'Fonds '
    return ("e.content.series = []; e.style.seriesStyles = {}; for (let i = 1; i <= %d; i++) { e.content.series.push({ seriesKey: 's' + i, label: '%s' + i,"
            " bindingId: null, cachedPoints: [10, 12, 9].map((v, j) => ({ x: 'T' + (j + 1), y: v + i })) }); e.style.seriesStyles['s' + i] = { color: '#2A78D6', lineWidthPt: 2, showMarkers: false }; }") % (n, nom)


# --- D1 -------------------------------------------------------------------------------------------------------------
def test_d1_legende_contenu_dans_son_cadre(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('g1', w=.3, h=.4)])
    # reproduction du cas du contre-audit : cadre manuel de 10,8 pt de haut (2 séries) → le 2e libellé sortait du graphique
    modifier_el(page, pid, 'g1', "e.style.layout = { legend: { x: 0.1, y: 0.9, w: 0.3, h: 0.05 } }")
    r = boites(page, 'g1', '.dm-workspace-chart__legend text')
    assert len(r['boites']) == 2 and dedans(r['boites'], r['W'], r['H']), r
    lg = parts(page, 'g1')['legend']
    legs = [[b[0] / r['W'], b[1] / r['H'], b[2] / r['W'], b[3] / r['H']] for b in r['boites']]
    assert all(lg[0] - 1e-3 <= b[0] and b[2] <= lg[0] + lg[2] + 1e-3 and lg[1] - 1e-3 <= b[1] and b[3] <= lg[1] + lg[3] + 0.01 for b in legs), (lg, legs)   # cadre = contenu réel
    assert element(page, pid, 'g1')['style']['layout']['legend'] == {'x': 0.1, 'y': 0.9, 'w': 0.3, 'h': 0.05}   # rendu : modèle jamais réécrit
    # cinq séries (maximum du contrat) aux noms longs, cadre très étroit et très bas : rien ne sort, aucune entrée masquée
    modifier_el(page, pid, 'g1', series_n(5, True) + "; e.style.layout = { legend: { x: 0.5, y: 0.95, w: 0.05, h: 0.02 } }")
    r = boites(page, 'g1', '.dm-workspace-chart__legend text')
    assert len(r['boites']) == 5 and dedans(r['boites'], r['W'], r['H']), r
    # légende verticale, cadre trop étroit
    modifier_el(page, pid, 'g1', "e.style.legendPosition = 'right'; e.style.layout = { legend: { x: 0.9, y: 0.1, w: 0.02, h: 0.05 } }")
    r = boites(page, 'g1', '.dm-workspace-chart__legend text')
    assert len(r['boites']) == 5 and dedans(r['boites'], r['W'], r['H']), r
    # poignées : réduction forte → le cadre enregistré est celui du contenu (jamais un état incohérent), une entrée d'historique
    modifier_el(page, pid, 'g1', series_n(2) + "; e.style.legendPosition = 'bottom'; e.style.layout = { legend: { x: 0.05, y: 0.8, w: 0.8, h: 0.15 } }")
    cliquer(page, 'g1', .5, .5)
    lg = parts(page, 'g1')['legend']
    cliquer(page, 'g1', lg[0] + 0.01, lg[1] + lg[3] / 2)
    assert selection_part(page) == 'legend'
    h = page.locator('.dm-chart-part__handle[data-dir="nw"]').bounding_box()
    page.mouse.move(h['x'] + 3, h['y'] + 3); page.mouse.down(); page.mouse.move(h['x'] + 400, h['y'] + 300, steps=6); page.mouse.up()
    st = element(page, pid, 'g1')['style']['layout']['legend']
    r = boites(page, 'g1', '.dm-workspace-chart__legend text')
    assert len(r['boites']) == 2 and dedans(r['boites'], r['W'], r['H'])
    assert st['w'] >= 0.1 and st['h'] >= 0.05, st   # contenu de deux entrées : jamais réduit en dessous
    # graphique entier réduit après personnalisation : toujours dans le graphique
    modifier_el(page, pid, 'g1', "e.layout.width = 0.15; e.layout.height = 0.2")
    r = boites(page, 'g1', '.dm-workspace-chart__legend text')
    assert dedans(r['boites'], r['W'], r['H']), r


# --- D2 -------------------------------------------------------------------------------------------------------------
def test_d2_titres_bornes_par_leur_boite(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('g1', w=.3, h=.4), graphe('g2', kind='bar', x=.4, w=.3, h=.4)])
    for x, y in ((0.9, 0.99), (0.0, 0.0), (0.99, 0.0), (0.0, 0.99)):   # quatre coins
        modifier_el(page, pid, 'g1', f"e.style.layout = {{ title: {{ x: {x}, y: {y} }}, axisTitleX: {{ x: {x}, y: {y} }}, axisTitleY: {{ x: {x}, y: {y} }} }}")
        for sel in ('.dm-workspace-chart__title', '.dm-workspace-chart__axis-title'):
            r = boites(page, 'g1', sel)
            assert r['boites'] and dedans(r['boites'], r['W'], r['H'], tol=1.5), ((x, y), sel, r)
    # barres : titre de l'axe X vertical près du bas ; titre très long ; police agrandie après déplacement
    modifier_el(page, pid, 'g2', "e.style.layout = { axisTitleX: { x: 0.02, y: 0.95 } }")
    r = boites(page, 'g2', '.dm-workspace-chart__axis-title')
    assert dedans(r['boites'], r['W'], r['H'], tol=1.5), r
    modifier_el(page, pid, 'g1', "e.style.title = 'Un titre vraiment très long qui ne tiendra jamais sur la largeur du graphique'; e.style.fontSizePt = 20; e.style.layout = { title: { x: 0.7, y: 0.9 } }")
    r = boites(page, 'g1', '.dm-workspace-chart__title')
    assert dedans(r['boites'], r['W'], r['H'], tol=1.5), r
    assert element(page, pid, 'g1')['style']['layout']['title'] == {'x': 0.7, 'y': 0.9}   # modèle non réécrit au rendu
    # déplacement à la souris jusqu'au coin : enregistré borné (la boîte entière reste dans le graphique)
    modifier_el(page, pid, 'g1', "e.style.title = 'Titre'; e.style.fontSizePt = 11; delete e.style.layout")
    cliquer(page, 'g1', .5, .5)
    t = parts(page, 'g1')['title']
    cliquer(page, 'g1', t[0] + t[2] / 2, t[1] + t[3] / 2)
    glisser(page, 'g1', t[0] + t[2] / 2, t[1] + t[3] / 2, 2000, 2000)
    lay = element(page, pid, 'g1')['style']['layout']['title']
    t2 = parts(page, 'g1')['title']
    assert abs(lay['x'] + t2[2] - 1) < 2e-3 and abs(lay['y'] + t2[3] - 1) < 2e-3, (lay, t2)
    page.keyboard.press('Control+z')
    assert 'layout' not in element(page, pid, 'g1')['style']


# --- D3 -------------------------------------------------------------------------------------------------------------
def test_d3_textes_au_dessus_des_fonds(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('g1', w=.4, h=.5)])
    modifier_el(page, pid, 'g1', "e.style.background = '#FFFFFF'; e.style.plotArea = { background: '#1D4274', frameBorder: { enabled: true, sides: { top: true, right: true, bottom: true, left: true }, widthPt: 1, dash: 'solid', color: '#000000' } };"
                " e.style.layout = { title: { x: 0.35, y: 0.35 }, legend: { x: 0.3, y: 0.55, w: 0.5, h: 0.12 }, axisTitleX: { x: 0.45, y: 0.45 } }")
    ordre = noeud(page, 'g1').locator('svg.dm-workspace-chart').evaluate("""svg => { const k = [...svg.children];
      const i = sel => k.findIndex(n => n.matches(sel) || n.querySelector(sel));
      return { plot: i('[data-chart-part=plotArea]'), serie: i('[data-chart-part=series]'), titre: i('[data-chart-part=title]'), legende: i('[data-chart-part=legend]'), axe: i('[data-chart-part=axisTitleX]'), fond: k.findIndex(n => n.tagName === 'rect' && n.getAttribute('fill') === '#FFFFFF') }; }""")
    assert ordre['fond'] < ordre['plot'] < ordre['serie'] < min(ordre['titre'], ordre['legende'], ordre['axe']), ordre
    # le texte superposé reçoit le clic (priorité des zones de clic) et reste visible devant le fond opaque
    cliquer(page, 'g1', .5, .5)
    t = parts(page, 'g1')['title']
    cliquer(page, 'g1', t[0] + t[2] / 2, t[1] + t[3] / 2)
    assert selection_part(page) == 'title'
    vis = noeud(page, 'g1').locator('.dm-workspace-chart__title').evaluate("n => { const b = n.getBoundingClientRect(); const top = document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2); return n.contains(top) || top === n; }")
    assert vis


# --- D4 -------------------------------------------------------------------------------------------------------------
def test_d4_geste_annule_sans_modification_ni_historique(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('g1')])
    avant = element(page, pid, 'g1')
    expect(page.locator(UNDO)).to_be_disabled()
    for annulation in ('pointercancel', 'escape', 'blur'):
        cliquer(page, 'g1', .5, .5)
        fx, fy = libre_plot(page, 'g1')
        cliquer(page, 'g1', fx, fy)
        p0 = parts(page, 'g1')['plot']
        x, y = point(page, 'g1', fx, fy)
        page.mouse.move(x, y); page.mouse.down(); page.mouse.move(x - 60, y - 30, steps=5)
        if annulation == 'escape':
            page.keyboard.press('Escape')
        elif annulation == 'pointercancel':
            page.evaluate("() => document.dispatchEvent(new PointerEvent('pointercancel', { bubbles: true, pointerId: 1 }))")
        else:
            page.evaluate("() => window.dispatchEvent(new Event('blur'))")   # perte du focus de la fenêtre pendant le geste
        page.mouse.move(x - 80, y - 40, steps=3); page.mouse.up()
        assert parts(page, 'g1')['plot'] == p0, annulation
        box = page.locator('.dm-chart-part')
        if box.count():
            assert 'dragging' not in (box.get_attribute('class') or '')
        expect(page.locator(UNDO)).to_be_disabled()   # aucune entrée d'historique
    assert element(page, pid, 'g1') == avant
    # geste réussi, puis un second : exactement une entrée d'historique par geste
    for n in (1, 2):
        cliquer(page, 'g1', .5, .5)
        fx, fy = libre_plot(page, 'g1')
        cliquer(page, 'g1', fx, fy)
        glisser(page, 'g1', fx, fy, -20, -10)
    page.keyboard.press('Control+z'); page.keyboard.press('Control+z')
    expect(page.locator(UNDO)).to_be_disabled()
    assert 'layout' not in element(page, pid, 'g1')['style']


# --- D5 -------------------------------------------------------------------------------------------------------------
def test_d5_selection_ne_deforme_pas_les_donnees(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', kind='doughnut', w=.25, h=.4), graphe('gl', kind='line', x=.35, w=.3, h=.4)])
    modifier_el(page, pid, 'ga', "e.content.slices = [e.content.slices[0]]; e.style.sliceStyles = { p1: e.style.sliceStyles.p1 }")
    modifier_el(page, pid, 'gl', "e.style.seriesStyles.s1.lineWidthPt = 6")
    avant = {k: element(page, pid, k) for k in ('ga', 'gl')}
    geo = lambda eid, sel: noeud(page, eid).locator(sel).first.evaluate("n => [getComputedStyle(n).strokeWidth, n.getAttribute('stroke-width'), n.getAttribute('r'), n.getAttribute('d'), JSON.stringify(n.getBBox())]")
    g0 = geo('ga', '[data-chart-part=slice]'), geo('gl', 'path[data-chart-key=s1]')
    cliquer(page, 'ga', .5, .5)
    page.mouse.click(*sur(page, noeud(page, 'ga').locator('[data-chart-part=slice]')))
    assert noeud(page, 'ga').locator('.dm-chart-sel').count() == 1
    cliquer(page, 'gl', .5, .5)
    page.mouse.click(*sur(page, noeud(page, 'gl').locator('polyline[data-chart-key=s1]')))
    assert noeud(page, 'gl').locator('path.dm-chart-sel[data-chart-key=s1]').count() == 1
    g1 = geo('ga', '[data-chart-part=slice]'), geo('gl', 'path[data-chart-key=s1]')
    assert g0 == g1, (g0, g1)   # épaisseur de l'anneau, du tracé, rayon, tracé : identiques
    page.keyboard.press('Escape')
    assert {k: element(page, pid, k) for k in ('ga', 'gl')} == avant   # simple sélection : modèle inchangé


# --- D6 -------------------------------------------------------------------------------------------------------------
def test_d6_commandes_ciblent_le_seul_composant(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('g1')])
    avant = element(page, pid, 'g1')
    accueil(page)
    bordures, couleur_bord = page.locator('[aria-label="Bordures"]').first, page.locator('[aria-label="Couleur des bordures"] .dm-workspace-color__main').first
    opacite, texte = page.locator('.dm-workspace-opacity__range'), page.locator('[aria-label="Couleur du texte"] .dm-workspace-color__main').first
    remplissage = page.locator('[aria-label="Remplissage"] .dm-workspace-color__main').first
    # série : couleur seulement — ni bordures, ni opacité, ni police du graphique
    cliquer(page, 'g1', .5, .5)
    page.mouse.click(*sur(page, noeud(page, 'g1').locator('rect[data-chart-part="series"][data-chart-key="s1"]').nth(2)))
    for b in (bordures, couleur_bord, opacite, texte):
        expect(b).to_be_disabled()
    expect(remplissage).to_be_enabled()
    # titre : ni remplissage, ni bordures
    cliquer(page, 'g1', .5, .5)
    t = parts(page, 'g1')['title']
    cliquer(page, 'g1', t[0] + t[2] / 2, t[1] + t[3] / 2)
    for b in (bordures, remplissage, opacite):
        expect(b).to_be_disabled()
    # zone de traçage : son contour seul (le cadre P9 de la Chart Area reste intact)
    cliquer(page, 'g1', .5, .5)
    cliquer(page, 'g1', *libre_plot(page, 'g1'))
    bordures.click()
    page.locator('.dm-workspace-frame-picker__switch').click()
    page.keyboard.press('Escape')
    g = element(page, pid, 'g1')
    assert g['style']['plotArea']['frameBorder']['enabled'] and g['style'].get('frameBorder') == avant['style'].get('frameBorder')
    # graphique entier (Chart Area) : bordure du cadre P9, la zone de traçage n'est pas touchée
    cliquer(page, 'g1', .5, .5)
    bordures.click()
    page.locator('.dm-workspace-frame-picker__switch').click()
    page.keyboard.press('Escape')
    g2 = element(page, pid, 'g1')
    assert g2['style']['frameBorder']['enabled'] and g2['style']['plotArea'] == g['style']['plotArea']
    assert g2['content'] == avant['content']
    # palette ouverte pour la zone de traçage, puis clic sur une série : palette fermée, rien appliqué à la nouvelle cible
    cliquer(page, 'g1', .5, .5)
    cliquer(page, 'g1', *libre_plot(page, 'g1'))
    page.locator('[aria-label="Remplissage : choisir une couleur"]').first.click()
    expect(page.locator('.dm-palette')).to_be_visible()
    page.mouse.click(*sur(page, noeud(page, 'g1').locator('rect[data-chart-part="series"][data-chart-key="s2"]').nth(1)))
    expect(page.locator('.dm-palette')).to_have_count(0)
    g3 = element(page, pid, 'g1')
    assert g3['style'] == g2['style']


# --- D9-B / D9-C / D9-D / D9-E ----------------------------------------------------------------------------------------
def test_d9_graphique_vide_demi_anneau_verrou_et_cadre(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('gv', w=.3, h=.4), graphe('ga', kind='doughnut', x=.4, w=.25, h=.4), graphe('gl', x=.7, w=.25, h=.4, locked=True)])
    # D9-B : graphique sans observation — titre sélectionnable et déplaçable, fond personnalisable, données ajoutées ensuite
    modifier_el(page, pid, 'gv', "e.content.series.forEach(s => s.cachedPoints = [])")
    cliquer(page, 'gv', .5, .5)
    t = parts(page, 'gv')['title']
    cliquer(page, 'gv', t[0] + t[2] / 2, t[1] + t[3] / 2)
    assert selection_part(page) == 'title'
    glisser(page, 'gv', t[0] + t[2] / 2, t[1] + t[3] / 2, 40, 60)
    assert 'title' in element(page, pid, 'gv')['style']['layout']
    modifier_el(page, pid, 'gv', "e.content.series.forEach((s, i) => s.cachedPoints = [{ x: 'T1', y: 1 + i }, { x: 'T2', y: 2 }])")
    assert 'plot' in parts(page, 'gv') and 'title' in element(page, pid, 'gv')['style']['layout']
    # D9-C : anneau personnalisé → demi-anneau → anneau : propriétés en sommeil, rien perdu, contrat valide
    modifier_el(page, pid, 'ga', "e.style.plotArea = { background: '#DDEBF7' }; e.style.layout = { legend: { x: 0.5, y: 0.8, w: 0.45, h: 0.15 }, plot: { x: 0.1, y: 0.1, w: 0.5, h: 0.6 } }")
    perso = element(page, pid, 'ga')['style']
    cliquer(page, 'ga', .5, .5)
    page.get_by_role('tab', name='Création de graphique').click()
    page.locator('[aria-label="Modifier le type"]').first.click()
    page.locator('.dm-workspace-gallery__tile[aria-label$="Demi-anneau"]').click()
    expect(page.locator('.dm-workspace-toast--error')).to_have_count(0)
    demi = element(page, pid, 'ga')['style']
    assert demi['pie']['arc'] == 'half' and demi['plotArea'] == perso['plotArea'] and demi['layout'] == perso['layout']
    assert noeud(page, 'ga').locator('[data-chart-part=plotArea]').get_attribute('fill') == 'none'   # sans effet sur le demi-anneau
    page.reload(); page.wait_for_selector('.dm-workspace-slide [data-dm-element-id="ga"] svg')
    cliquer(page, 'ga', .5, .5)
    page.get_by_role('tab', name='Création de graphique').click()
    page.locator('[aria-label="Modifier le type"]').first.click()
    page.locator('.dm-workspace-gallery__tile[aria-label$=" Anneau"]').click()
    retour = element(page, pid, 'ga')['style']
    assert 'arc' not in (retour.get('pie') or {}) and retour['plotArea'] == perso['plotArea'] and retour['layout'] == perso['layout']
    assert noeud(page, 'ga').locator('[data-chart-part=plotArea]').get_attribute('fill') == '#DDEBF7'
    page.keyboard.press('Control+z')
    assert element(page, pid, 'ga')['style']['pie']['arc'] == 'half'
    # D9-D : verrou — position de la légende (Format), poignée de déplacement, rétablir : refusés ; couleur permise
    gl0 = element(page, pid, 'gl')
    cliquer(page, 'gl', .5, .5)
    assert page.locator('.dm-workspace-slide [data-dm-element-id="gl"] .dm-workspace-handle').count() == 0
    page.get_by_role('tab', name='Format').click()
    page.locator('.dm-workspace-ribbon').get_by_role('button', name='Légende : position', exact=True).click()   # P10-07 : menu du bouton Légende
    page.get_by_role('menuitem', name='Haut').click()
    expect(page.locator('.dm-workspace-toast').last).to_contain_text('verrouillé')
    assert element(page, pid, 'gl')['style'] == gl0['style']
    accueil(page)
    cliquer(page, 'gl', .5, .5)
    couleur(page, 14)
    assert element(page, pid, 'gl')['style']['background'] and element(page, pid, 'gl')['layout'] == gl0['layout']
    # D9-E : poignée « Déplacer le graphique entier » visible ; bande du cadre ; un composant sélectionné n'empêche rien
    l0 = element(page, pid, 'gv')['layout']   # lu avant la sélection (l'enregistrement désélectionne)
    cliquer(page, 'gv', .5, .5)
    cliquer(page, 'gv', *libre_plot(page, 'gv'))
    grip = page.locator('.dm-workspace-slide [data-dm-element-id="gv"] .dm-workspace-handle--move')
    expect(grip).to_be_visible()
    gb = grip.bounding_box()
    page.mouse.move(gb['x'] + gb['width'] / 2, gb['y'] + gb['height'] / 2); page.mouse.down(); page.mouse.move(gb['x'] + 60, gb['y'] + 40, steps=5); page.mouse.up()
    l1 = element(page, pid, 'gv')['layout']
    assert l1['x'] > l0['x'] and l1['width'] == l0['width'] and 'plot' not in element(page, pid, 'gv')['style'].get('layout', {})
    cliquer(page, 'gv', .5, .5)
    b = noeud(page, 'gv').bounding_box()
    page.mouse.move(b['x'] + b['width'] / 2, b['y'] + 3); page.mouse.down(); page.mouse.move(b['x'] + b['width'] / 2 - 50, b['y'] + 3, steps=5); page.mouse.up()
    assert element(page, pid, 'gv')['layout']['x'] < l1['x']   # saisie par le bord : graphique entier


# --- D10-B ------------------------------------------------------------------------------------------------------------
def test_d10_crochet_menu_contextuel_pour_p10_20(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('g1')])
    assert page.evaluate("() => (DeckMaker.workspace.contextMenuHooks || []).filter(h => h.dmChartParts).length") == 1
    cliquer(page, 'g1', .5, .5)
    x, y = point(page, 'g1', *libre_plot(page, 'g1'))
    page.mouse.click(x, y, button='right')            # le composant sous le pointeur devient la cible (capture)
    assert selection_part(page) == 'plotArea'
    expect(page.get_by_role('menuitem', name='Zone de traçage : couleur de remplissage…')).to_be_visible()
    page.keyboard.press('Escape')
    # appel tel que le fera P10-20 (extraMenuEntries : h(élément, api)) : mêmes entrées, même cible
    labels = page.evaluate("""async id => { const p = await (await fetch('api/projets/' + location.pathname.split('/').pop())).json();
      const e = p.slides.flatMap(s => s.elements).find(x => x.elementId === id);
      return DeckMaker.workspace.contextMenuHooks.filter(h => h.dmChartParts)[0](e, {}).map(i => i.label); }""", 'g1')
    assert labels and all(l.startswith('Zone de traçage') for l in labels), labels


# --- D11 --------------------------------------------------------------------------------------------------------------
def test_d11_legende_impossible_geste_refuse_sans_modifier(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', kind='doughnut', w=.25, h=.37)])
    modifier_el(page, pid, 'ga', "e.content.slices = Array.from({ length: 12 }, (_, i) => ({ sliceKey: 'p' + (i + 1), label: 'Part ' + (i + 1), value: 10 + i, bindingId: null }));"
                " e.style.sliceStyles = Object.fromEntries(e.content.slices.map((s, i) => [s.sliceKey, { color: '#2A78D6' }]));"
                " e.style.fontSizePt = 18; e.style.legendPosition = 'left'; e.style.layout = { legend: { x: 0.02, y: 0.02, w: 0.3, h: 0.5 } }")
    avant = element(page, pid, 'ga')
    assert page.locator(f'.dm-workspace-slide [data-dm-element-id="ga"] [data-legend-overflow="true"]').count() == 1   # impossibilité détectée au rendu
    cliquer(page, 'ga', .5, .5)
    lg = parts(page, 'ga')['legend']
    cliquer(page, 'ga', lg[0] + 0.01, lg[1] + lg[3] / 2)
    assert selection_part(page) == 'legend'
    b = noeud(page, 'ga').bounding_box()
    glisser(page, 'ga', lg[0] + 0.01, lg[1] + lg[3] / 2, 0.05 * b['width'], 0.02 * b['height'])
    expect(page.locator('.dm-workspace-toast').filter(has_text='Aucune modification enregistrée')).to_have_count(1)   # un seul message de geste
    expect(page.locator(UNDO)).to_be_disabled()
    assert element(page, pid, 'ga') == avant


def test_d11_message_unique_et_retour_valide_sans_toucher_aux_donnees(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', kind='doughnut', w=.25, h=.37)])
    modifier_el(page, pid, 'ga', "e.content.slices = Array.from({ length: 12 }, (_, i) => ({ sliceKey: 'p' + (i + 1), label: 'Part ' + (i + 1), value: 10 + i, bindingId: null }));"
                " e.style.sliceStyles = Object.fromEntries(e.content.slices.map((s, i) => [s.sliceKey, { color: '#' + (100000 + i * 7).toString(16).slice(0, 6).padEnd(6, '0') }]));"
                " e.style.fontSizePt = 18; e.style.legendPosition = 'left'; e.style.layout = { legend: { x: 0.02, y: 0.02, w: 0.3, h: 0.5 } }")
    avant = element(page, pid, 'ga')
    toasts = lambda: page.locator('.dm-workspace-toast').filter(has_text='ne peut pas tenir').count()
    for _ in range(3):   # sélections répétées : toujours un seul message
        cliquer(page, 'ga', .5, .5)
        page.keyboard.press('Escape')
    assert toasts() <= 1
    assert page.locator('[data-dm-element-id="ga"] [data-legend-overflow] title').count() == 1   # infobulle explicative
    # retour à une configuration valide : police réduite → plus d'alerte ; données, couleurs, identifiants inchangés
    modifier_el(page, pid, 'ga', "e.style.fontSizePt = 8; e.style.layout.legend.h = 0.9; e.style.layout.legend.w = 0.45")
    assert page.locator('[data-dm-element-id="ga"] [data-legend-overflow]').count() == 0
    apres = element(page, pid, 'ga')
    assert apres['content'] == avant['content'] and apres['style']['sliceStyles'] == avant['style']['sliceStyles'] and apres['bindings'] == avant['bindings']
