"""P12-31 — synchronisation bidirectionnelle des courbes (séries) et de leurs entrées de légende, dans le véritable Workspace.

Graphiques synthétiques (aucune donnée réelle). Le moteur de sélection est celui de P10-03 (ui.chartPart) : la surbrillance
(classe dm-chart-sel sur la série, halo dm-chart-legend-halo + classe dm-chart-legend-sel sur l'entrée de légende) est purement
visuelle, calculée à chaque rendu depuis ui.chartPart ; elle n'est ni dans le modèle, ni dans l'historique.
Vérifie : courbe → légende, légende → courbe, changement de série, désélection, menu « Modifier les séries », séries de
noms / couleurs identiques, types de graphiques, légende masquée / multiligne / repositionnée, couleur + Undo/Redo + F5,
absence de modification du modèle, glisser de la légende conservé, miniatures, clair / sombre, zooms.
"""
import json

import pytest
from playwright.sync_api import expect

from test_p5_batch3_clipboard import app, trame, save  # noqa: F401
from test_p6_batch02_textes import capture
from test_p10_01_composants_graphiques import (accueil, couleur, creer, element, glisser, graphe, noeud, parts,  # noqa: F401
                                               point, cliquer, selection_part, sur)

CREER_PERSO = """async ([id, specs]) => {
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
      e.content = { chartType: 'scatter', xKind: 'number', series: s.series.map((q, i) => ({ seriesKey: q.key, label: q.label, bindingId: null,
        cachedPoints: [1, 2, 3, 4].map(k => ({ x: k + i * 0.4, y: 2 + ((k * (i + 2)) % 3) + i })) })) };
      e.style.axisX = { show: true, title: null, format: { kind: 'number', decimals: 1, currency: null } };
    } else {
      e.content = { chartType: s.kind, xKind: 'category', series: s.series.map((q, i) => ({ seriesKey: q.key, label: q.label, bindingId: null,
        cachedPoints: [10, 14, 12, 16].map((v, k) => ({ x: 'T' + (k + 1), y: v + i * 3 + (k % 2) * i })) })) };
      e.style.axisX = { show: true, title: 'Trimestre', format: { kind: 'text', decimals: 0, currency: null } };
    }
    if (s.series) {
      e.style.seriesStyles = {};
      s.series.forEach(q => { e.style.seriesStyles[q.key] = Object.assign({ color: q.color, lineWidthPt: 2, showMarkers: false }, q.type ? { chartType: q.type } : {}); });
    }
    e.style.title = 'Graphique ' + s.eid; e.style.showTitle = true;
    e.style.showLegend = s.legend !== false; e.style.legendPosition = s.pos || 'bottom';
    if (s.layoutLegend) e.style.layout = { legend: s.layoutLegend };
    return e;
  });
  const r = await fetch('api/projets/' + id, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ projet: p, auteur: 'Test', base: p.trame.revision }) });
  if (!r.ok) throw Error(await r.text());
}"""

S3 = [{'key': 's1', 'label': 'Fonds A', 'color': '#2A78D6'}, {'key': 's2', 'label': 'Fonds B', 'color': '#1BAF7A'},
      {'key': 's3', 'label': 'Fonds C', 'color': '#EDA100'}]


def perso(page, pid, specs):
    page.evaluate(CREER_PERSO, [pid, specs])
    page.reload()
    page.wait_for_selector('.dm-workspace-slide [data-dm-element-id]')


def spec(eid, kind='line', series=None, x=.04, y=.08, w=.5, h=.6, **extra):
    return dict(eid=eid, kind=kind, series=series if series is not None else S3, layout={'x': x, 'y': y, 'width': w, 'height': h, 'rotation': 0}, **extra)


def texte(page, eid, key, kind='series'):
    return noeud(page, eid).locator(f'text[data-legend-kind="{kind}"][data-legend-key="{key}"]')


def pastille(page, eid, key, kind='series'):
    return noeud(page, eid).locator(f'[data-legend-sw-kind="{kind}"][data-legend-sw-key="{key}"]')


def courbe(page, eid, key, kind='series'):
    """Zone cliquable d'une série (polyline de saisie d'une courbe, sinon barre, point ou part)."""
    n = noeud(page, eid)
    sel = f'[data-chart-part="{kind}"][data-chart-key="{key}"]'
    for tag in ('polyline', 'rect', 'circle', 'path'):
        loc = n.locator(f'svg.dm-workspace-chart {tag}{sel}')
        if loc.count():
            return loc.first if tag in ('polyline', 'path') else loc.nth(1 if loc.count() > 1 else 0)
    raise AssertionError('série introuvable : ' + key)


def surligne_courbe(page, eid):
    """Clés des séries / parts en surbrillance sur la courbe (dm-chart-sel)."""
    return page.evaluate("""id => [...new Set([...document.querySelectorAll('.dm-workspace-slide [data-dm-element-id="' + id + '"] .dm-chart-sel')]
      .map(n => n.getAttribute('data-chart-key')))].sort()""", eid)


def surligne_legende(page, eid):
    """Clés des entrées de légende en surbrillance (halo posé dans la légende + entrée marquée)."""
    return page.evaluate("""id => {
      const n = document.querySelector('.dm-workspace-slide [data-dm-element-id="' + id + '"]');
      const halos = n.querySelectorAll('.dm-chart-legend-halo');
      const marked = [...n.querySelectorAll('.dm-chart-legend-sel')].map(x => x.getAttribute('data-legend-key') || x.getAttribute('data-legend-sw-key'));
      return { halos: halos.length, keys: [...new Set(marked)].sort() };
    }""", eid)


def choisir(page, eid):
    """1er clic : le graphique entier (convention P10-03, inchangée)."""
    page.mouse.click(*point(page, eid, .5, .5))


def clic(page, loc):
    page.mouse.click(*sur(page, loc))


def ouvrir_menu_series(page):
    page.get_by_role('tab', name='Création de graphique', exact=True).click()
    page.get_by_role('button', name='Modifier les séries', exact=True).click()
    menu = page.locator('.dm-workspace-menu--series:not([aria-hidden=true])')
    expect(menu).to_be_visible()
    return menu


def projet(page, pid):
    return save(page, pid)


def test_courbe_vers_legende_changement_et_deselection(app):  # noqa: F811
    page, pid = app()
    perso(page, pid, [spec('g1')])
    choisir(page, 'g1')
    assert surligne_courbe(page, 'g1') == [] and surligne_legende(page, 'g1')['halos'] == 0
    clic(page, courbe(page, 'g1', 's2'))
    assert surligne_courbe(page, 'g1') == ['s2']
    assert surligne_legende(page, 'g1') == {'halos': 1, 'keys': ['s2']}
    assert selection_part(page) is None   # pas de cadre pointillé : c'est la série
    capture(page, 'P12-31-courbe-vers-legende')
    # changement successif de série
    clic(page, courbe(page, 'g1', 's3'))
    assert surligne_courbe(page, 'g1') == ['s3'] and surligne_legende(page, 'g1') == {'halos': 1, 'keys': ['s3']}
    clic(page, courbe(page, 'g1', 's1'))
    assert surligne_courbe(page, 'g1') == ['s1'] and surligne_legende(page, 'g1') == {'halos': 1, 'keys': ['s1']}
    # désélection : Échap
    page.keyboard.press('Escape')
    assert surligne_courbe(page, 'g1') == [] and surligne_legende(page, 'g1') == {'halos': 0, 'keys': []}
    # désélection : clic sur le fond du graphique, puis hors du graphique
    clic(page, courbe(page, 'g1', 's2'))
    assert surligne_legende(page, 'g1')['keys'] == ['s2']
    page.mouse.click(*point(page, 'g1', .5, .01))
    assert surligne_courbe(page, 'g1') == [] and surligne_legende(page, 'g1')['halos'] == 0
    clic(page, courbe(page, 'g1', 's2'))
    sl = page.locator('.dm-workspace-slide').bounding_box()   # zone libre de la slide (hors graphique) : le graphique n'est plus sélectionné
    page.mouse.click(sl['x'] + sl['width'] * 0.93, sl['y'] + sl['height'] * 0.93)
    assert surligne_courbe(page, 'g1') == [] and surligne_legende(page, 'g1')['halos'] == 0


def test_legende_vers_courbe_texte_pastille_et_changement(app):  # noqa: F811
    page, pid = app()
    perso(page, pid, [spec('g1')])
    choisir(page, 'g1')
    clic(page, texte(page, 'g1', 's2'))
    assert surligne_courbe(page, 'g1') == ['s2']
    assert surligne_legende(page, 'g1') == {'halos': 1, 'keys': ['s2']}
    assert selection_part(page) is None
    capture(page, 'P12-31-legende-vers-courbe')
    clic(page, pastille(page, 'g1', 's3'))   # la pastille de couleur se comporte comme le libellé
    assert surligne_courbe(page, 'g1') == ['s3'] and surligne_legende(page, 'g1') == {'halos': 1, 'keys': ['s3']}
    clic(page, texte(page, 'g1', 's1'))
    assert surligne_courbe(page, 'g1') == ['s1'] and surligne_legende(page, 'g1') == {'halos': 1, 'keys': ['s1']}
    # un clic sur le fond de la légende (pas sur une entrée) = la légende elle-même, plus de série
    lg = parts(page, 'g1')['legend']
    b = noeud(page, 'g1').bounding_box()
    page.mouse.click(b['x'] + (lg[0] + lg[2] - 0.004) * b['width'], b['y'] + (lg[1] + lg[3] / 2) * b['height'])
    assert surligne_courbe(page, 'g1') == [] and surligne_legende(page, 'g1')['halos'] == 0
    assert selection_part(page) == 'legend'
    # Échap puis retour par une courbe
    page.keyboard.press('Escape')
    clic(page, texte(page, 'g1', 's3'))
    page.keyboard.press('Escape')
    assert surligne_courbe(page, 'g1') == [] and surligne_legende(page, 'g1')['halos'] == 0


def test_menu_modifier_les_series_synchronise(app):  # noqa: F811
    page, pid = app()
    perso(page, pid, [spec('g1')])
    choisir(page, 'g1')
    clic(page, texte(page, 'g1', 's3'))   # depuis la légende, menu fermé
    menu = ouvrir_menu_series(page)
    expect(menu.locator('#dm-series-pick')).to_have_value('s3')
    menu.locator('#dm-series-done').click()
    clic(page, courbe(page, 'g1', 's2'))   # depuis la courbe, menu fermé
    menu = ouvrir_menu_series(page)
    expect(menu.locator('#dm-series-pick')).to_have_value('s2')
    # menu ouvert : choisir une autre série dans la liste déplace la surbrillance (même état de sélection)
    menu.locator('#dm-series-pick').select_option('s1')
    assert surligne_courbe(page, 'g1') == ['s1'] and surligne_legende(page, 'g1') == {'halos': 1, 'keys': ['s1']}
    # un réglage du menu s'applique à la série sélectionnée
    menu = page.locator('.dm-workspace-menu--series:not([aria-hidden=true])')
    menu.locator('#dm-series-width').fill('5')
    menu.locator('#dm-series-width').dispatch_event('change')
    capture(page, 'P12-31-menu-synchronise')
    menu.locator('#dm-series-done').click()   # save() ferme le menu et désélectionne : lire le modèle APRÈS « Terminé »
    p = projet(page, pid)
    st = p['slides'][0]['elements'][0]['style']['seriesStyles']
    assert st['s1']['lineWidthPt'] == 5 and st['s2']['lineWidthPt'] == 2 and st['s3']['lineWidthPt'] == 2


def test_noms_et_couleurs_identiques(app):  # noqa: F811
    page, pid = app()
    series = [{'key': 's1', 'label': 'Fonds', 'color': '#2A78D6'}, {'key': 's2', 'label': 'Fonds', 'color': '#2A78D6'},
              {'key': 's3', 'label': 'Fonds', 'color': '#2A78D6'}]
    perso(page, pid, [spec('g1', series=series)])
    choisir(page, 'g1')
    clic(page, texte(page, 'g1', 's2'))
    assert surligne_courbe(page, 'g1') == ['s2'] and surligne_legende(page, 'g1') == {'halos': 1, 'keys': ['s2']}
    clic(page, courbe(page, 'g1', 's3'))
    assert surligne_courbe(page, 'g1') == ['s3'] and surligne_legende(page, 'g1') == {'halos': 1, 'keys': ['s3']}
    menu = ouvrir_menu_series(page)
    expect(menu.locator('#dm-series-pick')).to_have_value('s3')
    menu.locator('#dm-series-done').click()


def test_couleur_depuis_legende_et_courbe_undo_redo_f5(app):  # noqa: F811
    page, pid = app()
    perso(page, pid, [spec('g1')])
    avant = element(page, pid, 'g1')
    choisir(page, 'g1')
    clic(page, texte(page, 'g1', 's2'))
    accueil(page)
    couleur(page, 4)
    # courbe ET légende changent ensemble (même série), rien d'autre
    c2 = page.evaluate("""(id) => { const n = document.querySelector('.dm-workspace-slide [data-dm-element-id="' + id + '"]'); const t = n.querySelector('[data-chart-part="series"][data-chart-key="s2"]:not(polyline)');
      return ((t.getAttribute('fill') && t.getAttribute('fill') !== 'none' ? t.getAttribute('fill') : t.getAttribute('stroke')) || '').toUpperCase(); }""", 'g1')
    assert c2 != '#1BAF7A'
    assert page.evaluate("""([id, c]) => { const n = document.querySelector('.dm-workspace-slide [data-dm-element-id="' + id + '"]');
      const sw = n.querySelector('[data-legend-sw-key="s2"]'), tr = n.querySelector('[data-chart-part="series"][data-chart-key="s2"]:not(polyline)');
      const f = e => (e.getAttribute('fill') && e.getAttribute('fill') !== 'none' ? e.getAttribute('fill') : e.getAttribute('stroke') || '').toUpperCase();
      const l = n.querySelector('line[data-legend-sw-key="s2"]'); const lc = l ? l.getAttribute('stroke').toUpperCase() : f(sw);
      return lc === c.toUpperCase() && f(tr) === c.toUpperCase(); }""", ['g1', c2]), 'courbe et légende doivent porter la même couleur'
    assert surligne_courbe(page, 'g1') == ['s2'] and surligne_legende(page, 'g1')['keys'] == ['s2']   # la sélection survit
    e1 = element(page, pid, 'g1')   # element() enregistre PUIS désélectionne : à lire après les contrôles de sélection
    c2 = e1['style']['seriesStyles']['s2']['color']
    assert c2 != '#1BAF7A' and e1['style']['seriesStyles']['s1']['color'] == '#2A78D6' and e1['style']['seriesStyles']['s3']['color'] == '#EDA100'
    # depuis la courbe
    choisir(page, 'g1')
    clic(page, courbe(page, 'g1', 's3'))
    couleur(page, 7)
    e2 = element(page, pid, 'g1')
    assert e2['style']['seriesStyles']['s3']['color'] != '#EDA100' and e2['style']['seriesStyles']['s2']['color'] == c2
    # Undo / Redo
    page.keyboard.press('Control+z')
    assert element(page, pid, 'g1')['style']['seriesStyles']['s3']['color'] == '#EDA100'
    page.keyboard.press('Control+z')
    assert element(page, pid, 'g1')['style'] == avant['style']
    page.keyboard.press('Control+y')
    page.keyboard.press('Control+y')
    assert element(page, pid, 'g1')['style'] == e2['style']
    # sauvegarde + F5 : la couleur reste, aucune surbrillance (la sélection n'est jamais enregistrée)
    page.keyboard.press('Control+s')
    page.wait_for_timeout(300)
    page.reload()
    page.wait_for_selector('.dm-workspace-slide [data-dm-element-id]')
    assert element(page, pid, 'g1')['style'] == e2['style']
    assert surligne_courbe(page, 'g1') == [] and surligne_legende(page, 'g1')['halos'] == 0


def test_selection_ne_modifie_ni_modele_ni_historique(app):  # noqa: F811
    page, pid = app()
    perso(page, pid, [spec('g1')])
    avant = json.dumps(projet(page, pid), sort_keys=True)
    choisir(page, 'g1')
    for cible in (texte(page, 'g1', 's2'), courbe(page, 'g1', 's1'), pastille(page, 'g1', 's3'), texte(page, 'g1', 's1')):
        clic(page, cible)
    ouvrir_menu_series(page).locator('#dm-series-done').click()
    page.keyboard.press('Escape')
    page.keyboard.press('Control+s')
    page.wait_for_timeout(300)
    apres = projet(page, pid)
    a = json.loads(avant)
    for cle in ('trame',):   # métadonnées de révision exclues : seul le contenu des slides compte
        a.pop(cle, None); apres.pop(cle, None)
    assert a['slides'] == apres['slides'], 'une simple sélection ne doit rien modifier'
    # historique : « Annuler » n'a rien à annuler (aucune entrée créée par la sélection)
    page.keyboard.press('Control+z')
    assert projet(page, pid)['slides'] == a['slides']


def test_glisser_depuis_une_entree_deplace_toujours_la_legende(app):  # noqa: F811
    page, pid = app()
    perso(page, pid, [spec('g1', pos='bottom', w=.6, h=.7)])
    avant = element(page, pid, 'g1')   # element() enregistre puis DÉSÉLECTIONNE (clic dans le canevas) : sélectionner le graphique APRÈS
    choisir(page, 'g1')
    b = noeud(page, 'g1').bounding_box()
    dx, dy = 0.1 * b['width'], -0.05 * b['height']   # mêmes écarts que le déplacement de légende de P10-03 (test_p10_titre_legende_et_retour_automatique)
    x, y = sur(page, texte(page, 'g1', 's2'))
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + dx / 4, y + dy / 4, steps=4)
    page.mouse.move(x + dx, y + dy, steps=6)
    page.mouse.up()
    assert selection_part(page) == 'legend'   # avant element() : il enregistre puis désélectionne
    assert surligne_legende(page, 'g1')['halos'] == 0
    e = element(page, pid, 'g1')
    lay = (e['style'].get('layout') or {}).get('legend')
    assert lay and lay != (avant['style'].get('layout') or {}).get('legend'), 'la légende doit avoir été déplacée'
    assert e['content'] == avant['content'] and e['layout'] == avant['layout']
    page.keyboard.press('Control+z')
    assert (element(page, pid, 'g1')['style'].get('layout') or {}).get('legend') == (avant['style'].get('layout') or {}).get('legend')


TYPES = [
    ('column', S3), ('bar', S3), ('area', S3), ('line', S3), ('scatter', S3[:2]),
    ('combine', [dict(S3[0], type='column'), dict(S3[1], type='line'), dict(S3[2], type='line')]),
]


@pytest.mark.parametrize('type_,series', TYPES, ids=[t[0] for t in TYPES])
def test_types_de_graphiques_compatibles(app, type_, series):  # noqa: F811
    page, pid = app()
    kind = 'column' if type_ == 'combine' else type_
    perso(page, pid, [spec('g1', kind=kind, series=series, w=.6, h=.7)])
    choisir(page, 'g1')
    clic(page, texte(page, 'g1', 's2'))
    assert surligne_courbe(page, 'g1') == ['s2'], type_
    assert surligne_legende(page, 'g1') == {'halos': 1, 'keys': ['s2']}, type_
    cible = 's3' if type_ == 'area' else 's1'   # aires superposées : seule la série du dessus (s3) est cliquable sur sa surface
    clic(page, courbe(page, 'g1', cible))
    assert surligne_courbe(page, 'g1') == [cible] and surligne_legende(page, 'g1')['keys'] == [cible], type_
    menu = ouvrir_menu_series(page)
    expect(menu.locator('#dm-series-pick')).to_have_value(cible)
    menu.locator('#dm-series-done').click()
    capture(page, f'P12-31-type-{type_}')


@pytest.mark.parametrize('kind', ['pie', 'doughnut'])
def test_camembert_et_anneau_parts(app, kind):  # noqa: F811
    page, pid = app()
    perso(page, pid, [dict(eid='g1', kind=kind, layout={'x': .04, 'y': .08, 'width': .5, 'height': .7, 'rotation': 0})])
    choisir(page, 'g1')
    clic(page, texte(page, 'g1', 'p2', 'slice'))
    assert surligne_courbe(page, 'g1') == ['p2']
    assert surligne_legende(page, 'g1') == {'halos': 1, 'keys': ['p2']}
    clic(page, courbe(page, 'g1', 'p3', 'slice'))
    assert surligne_courbe(page, 'g1') == ['p3'] and surligne_legende(page, 'g1')['keys'] == ['p3']
    page.keyboard.press('Escape')
    assert surligne_courbe(page, 'g1') == [] and surligne_legende(page, 'g1')['halos'] == 0


def test_legende_masquee_multiligne_repositionnee(app):  # noqa: F811
    page, pid = app()
    longues = [{'key': 's%d' % i, 'label': 'Fonds actions internationales numéro %d' % i, 'color': c}
               for i, c in enumerate(['#2A78D6', '#1BAF7A', '#EDA100', '#C0392B', '#8E44AD'], 1)]   # 5 séries au plus par graphique (contrat du modèle)
    perso(page, pid, [
        spec('masque', legend=False, x=.02, y=.04, w=.4, h=.4),
        spec('multi', series=longues, x=.5, y=.04, w=.45, h=.5),
        spec('manuel', x=.02, y=.5, w=.5, h=.45, layoutLegend={'x': .55, 'y': .1, 'w': .4, 'h': .3}),
    ])
    # légende masquée : la courbe se synchronise avec le menu, aucune erreur
    choisir(page, 'masque')
    clic(page, courbe(page, 'masque', 's3'))
    assert surligne_courbe(page, 'masque') == ['s3'] and surligne_legende(page, 'masque') == {'halos': 0, 'keys': []}
    menu = ouvrir_menu_series(page)
    expect(menu.locator('#dm-series-pick')).to_have_value('s3')
    menu.locator('#dm-series-done').click()
    # légende multiligne
    choisir(page, 'multi')
    lignes = page.evaluate("""() => [...new Set([...document.querySelectorAll('[data-dm-element-id="multi"] text[data-legend-key]')].map(t => t.getAttribute('y')))].length""")
    assert lignes >= 2, 'la légende doit tenir sur plusieurs lignes'
    shown = page.evaluate("""() => [...document.querySelectorAll('[data-dm-element-id="multi"] text[data-legend-key]')].map(t => t.getAttribute('data-legend-key'))""")
    cible = shown[-1]
    clic(page, texte(page, 'multi', cible))
    assert surligne_courbe(page, 'multi') == [cible] and surligne_legende(page, 'multi') == {'halos': 1, 'keys': [cible]}
    capture(page, 'P12-31-legende-multiligne')
    # légende repositionnée manuellement
    choisir(page, 'manuel')
    clic(page, texte(page, 'manuel', 's2'))
    assert surligne_courbe(page, 'manuel') == ['s2'] and surligne_legende(page, 'manuel') == {'halos': 1, 'keys': ['s2']}


def test_miniatures_presentation_et_export_sans_surbrillance(app):  # noqa: F811
    page, pid = app()
    perso(page, pid, [spec('g1')])
    choisir(page, 'g1')
    clic(page, texte(page, 'g1', 's2'))
    assert surligne_legende(page, 'g1')['halos'] == 1
    n = page.evaluate("""() => document.querySelectorAll('.dm-workspace-thumbs .dm-chart-sel, .dm-workspace-thumbs .dm-chart-legend-sel, .dm-workspace-thumbs .dm-chart-legend-halo, .dm-workspace-thumbs .dm-chart-part').length""")
    assert n == 0, 'aucune surbrillance dans les miniatures'
    # le modèle enregistré ne contient aucune trace de la surbrillance
    brut = json.dumps(projet(page, pid))
    for marque in ('dm-chart-sel', 'dm-chart-legend', 'halo'):
        assert marque not in brut
    # rendu hors édition (même moteur que l'export / la présentation) : le SVG recalculé depuis le modèle est sans surbrillance
    propre = page.evaluate("""async id => { const p = await (await fetch('api/projets/' + id)).json(); const e = p.slides[0].elements[0];
      const host = document.createElement('div'); document.body.appendChild(host);
      DeckMaker.workspace.charts.render(host, e);
      const s = host.innerHTML; host.remove();
      return s; }""", pid)
    assert 'data-legend-sw-key' in propre, 'le rendu direct du modèle doit être produit'
    assert 'dm-chart-sel' not in propre and 'dm-chart-legend-halo' not in propre and 'dm-chart-legend-sel' not in propre


@pytest.mark.parametrize('theme,zoom', [('light', '1'), ('dark', '1'), ('light', '0.5'), ('dark', '2')], ids=['clair-100', 'sombre-100', 'clair-50', 'sombre-200'])
def test_clair_sombre_et_zooms(app, theme, zoom):  # noqa: F811
    page, pid = app()
    perso(page, pid, [spec('g1', w=.6, h=.7)])
    if theme == 'dark':
        page.evaluate("document.documentElement.setAttribute('data-theme', 'dark')")
    page.locator('select:has(option[value="fit"])').select_option(zoom)
    page.wait_for_timeout(200)
    page.locator('.dm-workspace-slide [data-dm-element-id="g1"]').scroll_into_view_if_needed()
    choisir(page, 'g1')
    clic(page, texte(page, 'g1', 's2'))
    assert surligne_courbe(page, 'g1') == ['s2'] and surligne_legende(page, 'g1') == {'halos': 1, 'keys': ['s2']}
    # le halo entoure bien l'entrée visible (même zone que le libellé et la pastille)
    ok = page.evaluate("""id => { const n = document.querySelector('.dm-workspace-slide [data-dm-element-id="' + id + '"]');
      const h = n.querySelector('.dm-chart-legend-halo').getBoundingClientRect(), t = n.querySelector('text[data-legend-key="s2"]').getBoundingClientRect(),
        s = n.querySelector('[data-legend-sw-key="s2"]').getBoundingClientRect();
      return h.width > 0 && h.left <= Math.min(t.left, s.left) + 1 && h.right >= Math.max(t.right, s.right) - 1 && h.top <= t.top + 1 && h.bottom >= t.bottom - 1; }""", 'g1')
    assert ok, 'le halo doit couvrir la pastille et le libellé'
    capture(page, f'P12-31-{theme}-zoom{zoom}')
    clic(page, courbe(page, 'g1', 's1'))
    assert surligne_legende(page, 'g1')['keys'] == ['s1']


def test_c1_menu_series_reste_ouvert_et_suit(app):  # noqa: F811
    page, pid = app()
    perso(page, pid, [spec('g1', w=.45), spec('g2', x=.5, w=.45)])
    choisir(page, 'g1')
    avant = projet(page, pid)['slides']
    choisir(page, 'g1')   # save() désélectionne
    menu = ouvrir_menu_series(page)
    for cible, cle in ((courbe(page, 'g1', 's2'), 's2'), (texte(page, 'g1', 's3'), 's3'), (pastille(page, 'g1', 's1'), 's1')):
        clic(page, cible)
        expect(menu).to_be_visible()
        expect(menu.locator('#dm-series-pick')).to_have_value(cle)
        assert surligne_courbe(page, 'g1') == [cle] and surligne_legende(page, 'g1') == {'halos': 1, 'keys': [cle]}
    capture(page, 'P12-31-C1-menu-ouvert-suit')
    assert projet(page, pid)['slides'] == avant   # sélectionner ne modifie aucune donnée
    choisir(page, 'g1')
    menu = ouvrir_menu_series(page)
    page.keyboard.press('Escape')
    expect(menu).to_have_count(0)


def test_c1_menu_series_fermetures_conservees(app):  # noqa: F811
    page, pid = app()
    perso(page, pid, [spec('g1', w=.45), spec('g2', x=.5, w=.45)])
    choisir(page, 'g1')
    menu = ouvrir_menu_series(page)
    clic(page, courbe(page, 'g1', 's2'))
    expect(menu).to_be_visible()
    page.keyboard.press('Escape')   # focus sur le graphique : Échap ferme quand même le menu
    expect(menu).to_have_count(0)
    assert surligne_courbe(page, 'g1') == ['s2']
    menu = ouvrir_menu_series(page)
    clic(page, courbe(page, 'g2', 's1'))   # autre graphique : fermeture
    expect(menu).to_have_count(0)
    choisir(page, 'g1')
    clic(page, courbe(page, 'g1', 's1'))
    menu = ouvrir_menu_series(page)
    page.mouse.click(*point(page, 'g1', .5, .005))   # cadre du graphique : fermeture
    expect(menu).to_have_count(0)
    menu = ouvrir_menu_series(page)
    page.mouse.dblclick(*sur(page, texte(page, 'g1', 's2')))   # renommage : fermeture
    expect(menu).to_have_count(0)
    page.keyboard.press('Escape')
    page.get_by_role('tab', name='Création de graphique', exact=True).click()
    page.get_by_role('button', name='Quadrillage', exact=False).first.click()   # autre menu : comportement inchangé
    grille = page.locator('.dm-workspace-menu--grid:not([aria-hidden=true])')
    expect(grille).to_be_visible()
    clic(page, courbe(page, 'g1', 's3'))
    expect(grille).to_have_count(0)


@pytest.mark.parametrize('series', [S3[:1], S3], ids=['1-serie', '3-series'])
def test_c1_legende_compacte_reste_selectionnable(app, series):  # noqa: F811
    from test_p10_01_composants_graphiques import point_legende_hors_entree
    page, pid = app()
    perso(page, pid, [spec('g1', series=series, w=.45)])
    choisir(page, 'g1')
    cadre = parts(page, 'g1')['legend']
    x0, y0 = point(page, 'g1', cadre[0], cadre[1])
    x1, y1 = point(page, 'g1', cadre[0] + cadre[2], cadre[1] + cadre[3])
    libre = page.evaluate("""([x0, y0, x1, y1]) => { let n = 0, t = 0; for (let x = x0 + 1; x < x1; x += 2) for (let y = y0 + 1; y < y1; y += 2) {
      const e = document.elementFromPoint(x, y); t++; if (e && !e.closest('[data-legend-key],[data-legend-sw-key]')) n++; } return n / t; }""", [x0, y0, x1, y1])
    print('legende', len(series), 'largeur', round(x1 - x0), 'hauteur', round(y1 - y0), 'part hors entrees', round(libre, 2))
    assert libre > .2
    cliquer(page, 'g1', *point_legende_hors_entree(page, 'g1'))
    assert selection_part(page) == 'legend'
