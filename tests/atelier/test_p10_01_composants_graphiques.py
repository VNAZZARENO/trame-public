"""P10-03 / P10-04 / P10-05 — composants internes des graphiques dans le véritable Workspace (Playwright, serveur local).

Graphiques synthétiques (aucune donnée réelle). Vérifie : 1er clic = graphique, clic suivant = composant ; Plot Area
distincte des séries ; déplacement et redimensionnement sans toucher à la géométrie extérieure ; Undo/Redo ; sauvegarde
et F5 ; couleur d'une série, d'une part, d'un nuage par série ; fonds et opacités indépendants ; contour uniforme de la
Plot Area ; verrouillage (positions fixes, couleurs permises) ; membre d'un groupe ; palettes en aperçus ; clic droit.
"""
import json

from playwright.sync_api import expect

from test_p5_batch3_clipboard import app, trame, save  # noqa: F401
from test_p6_batch02_textes import capture

CATS = ['T1', 'T2', 'T3', 'T4']


def graphe(eid, kind='column', x=.06, y=.1, w=.5, h=.6, **extra):
    return dict(eid=eid, kind=kind, layout={'x': x, 'y': y, 'width': w, 'height': h, 'rotation': 0}, **extra)


def creer(page, pid, specs):
    """Graphiques synthétiques posés sur la slide 1 (colonnes, courbe, nuage, anneau)."""
    page.evaluate("""async ([id, specs]) => {
      const p = await (await fetch('api/projets/' + id)).json(), U = DeckMaker.utils;
      p.slides[0].elements = specs.map(s => {
        const e = U.createElement('chart', { name: 'Graphique ' + s.eid });
        e.elementId = s.eid; e.layout = s.layout; e.bindings = [];
        if (s.kind === 'doughnut' || s.kind === 'pie') {
          e.content = { chartType: s.kind, xKind: 'category', series: [], slices: [['p1', 'Actions', 50], ['p2', 'Obligations', 30], ['p3', 'Monétaire', 20]].map(q => ({ sliceKey: q[0], label: q[1], value: q[2], bindingId: null })) };
          delete e.style.seriesStyles;
          e.style.sliceStyles = { p1: { color: '#2A78D6' }, p2: { color: '#1BAF7A' }, p3: { color: '#EDA100' } };
          e.style.pie = { holeRatio: s.kind === 'doughnut' ? 0.5 : 0 };
        } else if (s.kind === 'scatter') {
          e.content = { chartType: 'scatter', xKind: 'number', series: [
            { seriesKey: 's1', label: 'Nuage A', bindingId: null, cachedPoints: [[1, 2], [2, 3.5], [3, 2.5], [4, 4]].map(q => ({ x: q[0], y: q[1] })) },
            { seriesKey: 's2', label: 'Nuage B', bindingId: null, cachedPoints: [[1.5, 1], [2.5, 1.5], [3.5, 3], [4.5, 2]].map(q => ({ x: q[0], y: q[1] })) }] };
          e.style.axisX = { show: true, title: null, format: { kind: 'number', decimals: 1, currency: null } };
        } else {
          e.content = { chartType: s.kind, xKind: 'category', series: [
            { seriesKey: 's1', label: 'Fonds A', bindingId: null, cachedPoints: [10, 14, 12, 16].map((v, i) => ({ x: 'T' + (i + 1), y: v })) },
            { seriesKey: 's2', label: 'Fonds B', bindingId: null, cachedPoints: [6, 8, 11, 9].map((v, i) => ({ x: 'T' + (i + 1), y: v })) }] };
          e.style.axisX = { show: true, title: 'Trimestre', format: { kind: 'text', decimals: 0, currency: null } };
          e.style.axisY.title = 'Valeur';
        }
        if (e.content.series.length) e.style.seriesStyles = { s1: { color: '#2A78D6', lineWidthPt: 2, showMarkers: false }, s2: { color: '#1BAF7A', lineWidthPt: 2, showMarkers: false } };
        e.style.title = 'Graphique ' + s.eid; e.style.showTitle = true; e.style.showLegend = true; e.style.legendPosition = 'bottom';
        if (s.locked) e.locked = true;
        if (s.group) { e.groupId = s.group; e.groupName = 'Groupe test'; }
        return e;
      });
      if (specs.some(s => s.group)) {   // un groupe a au moins deux membres : une forme synthétique
        const f = U.createElement('shape', { name: 'Forme du groupe' });
        f.elementId = 'f-grp'; f.layout = { x: .62, y: .1, width: .1, height: .1, rotation: 0 }; f.groupId = specs.find(s => s.group).group; f.groupName = 'Groupe test';
        p.slides[0].elements.push(f);
      }
      const r = await fetch('api/projets/' + id, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ projet: p, auteur: 'Test', base: p.trame.revision }) });
      if (!r.ok) throw Error(await r.text());
    }""", [pid, specs])
    page.reload()
    page.wait_for_selector('.dm-workspace-slide [data-dm-element-id]')


def noeud(page, eid):
    return page.locator(f'.dm-workspace-slide [data-dm-element-id="{eid}"]')


def parts(page, eid):
    return json.loads(noeud(page, eid).locator('svg.dm-workspace-chart').get_attribute('data-chart-parts'))


def point(page, eid, fx, fy):
    b = noeud(page, eid).bounding_box()
    return b['x'] + fx * b['width'], b['y'] + fy * b['height']


def cliquer(page, eid, fx, fy):
    page.mouse.click(*point(page, eid, fx, fy))


def point_legende_hors_entree(page, eid):
    """P12-31 : un clic SUR une entrée de légende (libellé ou pastille) sélectionne désormais la série correspondante ; la légende
    entière reste sélectionnée par un clic dans son cadre, HORS des entrées. Premier point du cadre de la légende (fractions) qui
    n'est pas sous une entrée."""
    lg = parts(page, eid)['legend']
    for j in range(1, 12):
        for i in range(1, 24):
            fx, fy = lg[0] + lg[2] * i / 24, lg[1] + lg[3] * j / 12
            x, y = point(page, eid, fx, fy)
            if page.evaluate("([x, y]) => { const e = document.elementFromPoint(x, y); return !!e && !e.closest('[data-legend-key],[data-legend-sw-key]'); }", [x, y]):
                return fx, fy
    raise AssertionError('aucun point libre dans le cadre de la légende')


def glisser(page, eid, fx, fy, dx, dy):
    x, y = point(page, eid, fx, fy)
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + dx / 2, y + dy / 2, steps=4)
    page.mouse.move(x + dx, y + dy, steps=4)
    page.mouse.up()


def sur(page, locator):
    """Point écran situé SUR l'élément SVG visé (premier point de sa boîte où elementFromPoint le renvoie)."""
    pt = locator.evaluate("""el => { const r = el.getBoundingClientRect();
      for (let j = 1; j < 16; j++) for (let i = 1; i < 16; i++) { const x = r.left + r.width * i / 16, y = r.top + r.height * j / 16;
        if (document.elementFromPoint(x, y) === el) return [x, y]; } return null; }""")
    assert pt, 'élément non cliquable'
    return pt


def couleur(page, rang):
    page.locator('[aria-label="Remplissage : choisir une couleur"]').first.click()
    page.locator('.dm-palette .dm-palette__sw').nth(rang).click()


def element(page, pid, eid):
    p = save(page, pid)
    return next(e for s in p['slides'] for e in s['elements'] if e['elementId'] == eid)


def selection_part(page):
    return page.locator('.dm-workspace-slide .dm-chart-part').get_attribute('data-part') if page.locator('.dm-workspace-slide .dm-chart-part').count() else None


def accueil(page):
    page.get_by_role('tab', name='Accueil', exact=True).click()


def libre_plot(page, eid):
    """Point libre de la Plot Area (au-dessus des barres les plus basses, entre deux catégories)."""
    p = parts(page, eid)['plot']
    return p[0] + p[2] * 0.02, p[1] + p[3] * 0.06


def test_p10_selection_plot_area_serie_et_deplacement(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('g1')])
    avant = element(page, pid, 'g1')
    # 1er clic : le graphique entier (aucun composant)
    cliquer(page, 'g1', .5, .5)
    assert page.locator('.dm-workspace-slide .dm-chart-part').count() == 0
    # clic dans l'espace libre de la Plot Area : la zone de traçage, pas une série
    cliquer(page, 'g1', *libre_plot(page, 'g1'))
    assert selection_part(page) == 'plotArea'
    capture(page, 'P10-03-plot-area-selectionnee')
    # clic sur une barre : la série
    page.mouse.click(*sur(page, noeud(page, 'g1').locator('rect[data-chart-part="series"][data-chart-key="s1"]').nth(3)))
    assert page.locator('.dm-workspace-slide .dm-chart-sel').count() >= 4
    assert noeud(page, 'g1').locator('.dm-chart-sel[data-chart-key="s2"]').count() == 0
    assert page.locator('.dm-workspace-slide .dm-chart-part').count() == 0
    capture(page, 'P10-03-serie-selectionnee')
    # déplacer la Plot Area : géométrie extérieure inchangée, une seule entrée d'historique
    cliquer(page, 'g1', *libre_plot(page, 'g1'))
    p0 = parts(page, 'g1')['plot']
    fx, fy = libre_plot(page, 'g1')
    b = noeud(page, 'g1').bounding_box()
    glisser(page, 'g1', fx, fy, -0.06 * b['width'], -0.05 * b['height'])   # vers le haut à gauche (à droite : borné par la Chart Area)
    p1 = parts(page, 'g1')['plot']
    assert abs((p1[0] - p0[0]) + 0.06) < 0.01 and abs((p1[1] - p0[1]) + 0.05) < 0.01, (p0, p1)
    assert abs(p1[2] - p0[2]) < 0.002 and abs(p1[3] - p0[3]) < 0.002
    g = element(page, pid, 'g1')
    assert g['layout'] == avant['layout'] and g['content'] == avant['content'] and g['bindings'] == avant['bindings']
    assert g['style']['layout']['plot']['x'] == round(p1[0], 5)
    # Undo / Redo
    page.keyboard.press('Control+z')
    assert abs(parts(page, 'g1')['plot'][0] - p0[0]) < 1e-3
    page.keyboard.press('Control+y')
    assert abs(parts(page, 'g1')['plot'][0] - p1[0]) < 1e-3
    # sauvegarde et F5
    g = element(page, pid, 'g1')
    page.reload()
    page.wait_for_selector('.dm-workspace-slide [data-dm-element-id="g1"] svg')
    assert abs(parts(page, 'g1')['plot'][0] - p1[0]) < 1e-3
    assert element(page, pid, 'g1')['style'] == g['style']
    # redimensionner la Plot Area par une poignée
    cliquer(page, 'g1', .5, .5)
    cliquer(page, 'g1', *libre_plot(page, 'g1'))
    h = page.locator('.dm-chart-part__handle[data-dir="se"]')
    hb = h.bounding_box()
    page.mouse.move(hb['x'] + 3, hb['y'] + 3); page.mouse.down(); page.mouse.move(hb['x'] - 30, hb['y'] - 20, steps=5); page.mouse.up()
    p2 = parts(page, 'g1')['plot']
    assert p2[2] < p1[2] - 0.03 and abs(p2[0] - p1[0]) < 1e-3, (p1, p2)
    # Échap : retour au graphique entier
    page.keyboard.press('Escape')
    assert page.locator('.dm-workspace-slide .dm-chart-part').count() == 0
    assert element(page, pid, 'g1')['layout'] == avant['layout']


def test_p10_titre_legende_et_retour_automatique(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('g1')])
    cliquer(page, 'g1', .5, .5)
    t = parts(page, 'g1')['title']
    cliquer(page, 'g1', t[0] + t[2] / 2, t[1] + t[3] / 2)
    assert selection_part(page) == 'title'
    assert page.locator('.dm-chart-part__handle').count() == 0            # titre : déplacement seul
    b = noeud(page, 'g1').bounding_box()
    glisser(page, 'g1', t[0] + t[2] / 2, t[1] + t[3] / 2, 0.2 * b['width'], 0.03 * b['height'])
    st = element(page, pid, 'g1')['style']
    assert set(st['layout']['title']) == {'x', 'y'} and st['layout']['title']['x'] > t[0] + 0.15
    # légende : déplacement puis redimensionnement
    cliquer(page, 'g1', .5, .5)
    lg = parts(page, 'g1')['legend']
    lx, ly = point_legende_hors_entree(page, 'g1')   # P12-31 : hors des entrées (un clic sur une entrée sélectionne sa série)
    cliquer(page, 'g1', lx, ly)
    assert selection_part(page) == 'legend'
    assert page.locator('.dm-chart-part__handle').count() == 8
    glisser(page, 'g1', lx, ly, 0.1 * b['width'], -0.05 * b['height'])
    st = element(page, pid, 'g1')['style']
    assert set(st['layout']['legend']) == {'x', 'y', 'w', 'h'}
    capture(page, 'P10-03-titre-legende-deplaces')
    # titre d'axe Y : déplacement
    cliquer(page, 'g1', .5, .5)
    ay = parts(page, 'g1')['axisTitleY']
    cliquer(page, 'g1', ay[0] + ay[2] / 2, ay[1] + ay[3] / 2)
    assert selection_part(page) == 'axisTitleY'
    # clic droit : rétablir la position automatique de la légende seule
    cliquer(page, 'g1', .5, .5)
    lg = parts(page, 'g1')['legend']
    x, y = point(page, 'g1', lg[0] + 0.01, lg[1] + lg[3] / 2)
    page.mouse.click(x, y, button='right')
    page.get_by_role('menuitem', name='Légende : rétablir la position automatique').click()
    st = element(page, pid, 'g1')['style']
    assert 'legend' not in st['layout'] and 'title' in st['layout']


def test_p10_fonds_opacites_contour_et_couleur_de_serie(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('g1')])
    avant = element(page, pid, 'g1')
    accueil(page)
    cliquer(page, 'g1', .5, .5)
    slider = page.locator('.dm-workspace-opacity__range')
    expect(slider).to_be_disabled()                                         # Chart Area sans fond : rien à rendre transparent
    # fond de la Chart Area (graphique entier) : Remplissage d'Accueil › Police
    page.locator('[aria-label="Remplissage : choisir une couleur"]').first.click()
    page.locator('.dm-palette .dm-palette__sw[data-color="#FFFFFF"]').first.click()
    st = element(page, pid, 'g1')['style']
    assert st['background'] == '#FFFFFF' and 'backgroundOpacity' not in st
    # Plot Area : fond propre, opaque par défaut, puis 40 %
    cliquer(page, 'g1', .5, .5)
    cliquer(page, 'g1', *libre_plot(page, 'g1'))
    couleur(page, 14)
    st = element(page, pid, 'g1')['style']
    assert st['plotArea']['background'] and 'opacity' not in st['plotArea'] and st['background'] == '#FFFFFF'
    cliquer(page, 'g1', .5, .5)
    cliquer(page, 'g1', *libre_plot(page, 'g1'))
    expect(slider).to_be_enabled()
    slider.fill('40')
    slider.dispatch_event('change')
    expect(page.locator('.dm-workspace-opacity__value')).to_have_value('40')   # P12-07 : champ numérique synchronisé (texte « 40 % » avant)
    st = element(page, pid, 'g1')['style']
    assert st['plotArea']['opacity'] == 0.4 and 'backgroundOpacity' not in st     # opacités indépendantes
    # contour de la Plot Area : interrupteur ON → quatre côtés ; cadre P9 de la Chart Area inchangé
    cliquer(page, 'g1', .5, .5)
    cliquer(page, 'g1', *libre_plot(page, 'g1'))
    page.locator('[aria-label="Bordures"]').first.click()
    assert page.locator('.dm-workspace-frame-picker__side').count() == 0
    page.locator('.dm-workspace-frame-picker__switch').click()
    page.keyboard.press('Escape')
    st = element(page, pid, 'g1')['style']
    assert st['plotArea']['frameBorder']['enabled'] and all(st['plotArea']['frameBorder']['sides'].values())
    assert st.get('frameBorder') == avant['style'].get('frameBorder')
    capture(page, 'P10-05-fonds-opacite-contour')
    # couleur d'une seule série depuis Accueil
    cliquer(page, 'g1', .5, .5)
    page.mouse.click(*sur(page, noeud(page, 'g1').locator('rect[data-chart-part="series"][data-chart-key="s2"]').nth(2)))
    couleur(page, 30)
    g = element(page, pid, 'g1')
    assert g['style']['seriesStyles']['s2']['color'] != avant['style']['seriesStyles']['s2']['color']
    assert g['style']['seriesStyles']['s1'] == avant['style']['seriesStyles']['s1']
    assert g['content'] == avant['content'] and g['bindings'] == avant['bindings']


def test_p10_verrou_groupe_part_nuage_et_palettes(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('gv', locked=True, w=.3, h=.4), graphe('ga', kind='doughnut', x=.4, y=.1, w=.25, h=.4),
                      graphe('gn', kind='scatter', x=.06, y=.55, w=.3, h=.4), graphe('gg', x=.62, y=.3, w=.33, h=.4, group='grp-t')])
    # verrouillé : composant sélectionnable, pas déplaçable, couleur permise
    av = element(page, pid, 'gv')
    cliquer(page, 'gv', .5, .5)
    cliquer(page, 'gv', *libre_plot(page, 'gv'))
    assert selection_part(page) == 'plotArea' and page.locator('.dm-chart-part__handle').count() == 0
    b = noeud(page, 'gv').bounding_box()
    glisser(page, 'gv', *libre_plot(page, 'gv'), 0.1 * b['width'], 0.1 * b['height'])
    expect(page.locator('.dm-workspace-toast').last).to_contain_text('verrouillé')
    accueil(page)
    cliquer(page, 'gv', .5, .5)
    cliquer(page, 'gv', *libre_plot(page, 'gv'))
    couleur(page, 14)
    gv = element(page, pid, 'gv')
    assert 'layout' not in gv['style'] and gv['layout'] == av['layout'] and gv['style']['plotArea']['background']
    # anneau : une part seule
    cliquer(page, 'ga', .5, .5)
    page.mouse.click(*sur(page, noeud(page, 'ga').locator('[data-chart-part="slice"][data-chart-key="p2"]')))
    assert noeud(page, 'ga').locator('.dm-chart-sel[data-chart-key="p2"]').count() == 1
    couleur(page, 30)
    ga = element(page, pid, 'ga')
    assert ga['style']['sliceStyles']['p2']['color'] != '#1BAF7A' and ga['style']['sliceStyles']['p1']['color'] == '#2A78D6'
    assert [s['value'] for s in ga['content']['slices']] == [50, 30, 20]
    # nuage : un point sélectionne toute sa série
    cliquer(page, 'gn', .5, .5)
    page.mouse.click(*sur(page, noeud(page, 'gn').locator('circle[data-chart-key="s2"]').nth(1)))
    assert noeud(page, 'gn').locator('circle.dm-chart-sel[data-chart-key="s2"]').count() == 4
    # membre d'un groupe : le premier clic vise le groupe ; après double-clic (membre seul), les composants
    cliquer(page, 'gg', .5, .5)
    cliquer(page, 'gg', *libre_plot(page, 'gg'))
    assert page.locator('.dm-workspace-slide .dm-chart-part').count() == 0
    page.mouse.dblclick(*point(page, 'gg', .5, .5))
    cliquer(page, 'gg', *libre_plot(page, 'gg'))
    assert selection_part(page) == 'plotArea'
    # palettes : aperçus des couleurs (nom en infobulle), application à toutes les séries
    cliquer(page, 'gn', .5, .5)
    page.get_by_role('tab', name='Création de graphique').click()
    page.locator('[aria-label="Palette"]').first.click()
    items = page.locator('.dm-workspace-menu--palettes .dm-workspace-menu__item')
    assert items.count() >= 1 and items.first.locator('.dm-palette-strip__swatch').count() >= 3
    assert items.first.get_attribute('aria-label').startswith('Palette ')
    capture(page, 'P10-04-palettes-apercus')
    items.first.click()
    gn = element(page, pid, 'gn')
    assert gn['style']['seriesStyles']['s1']['color'] and gn['content']['series'][0]['cachedPoints'][0] == {'x': 1, 'y': 2}
