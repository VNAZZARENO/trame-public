"""P10-06 D7 — les DONNÉES du graphique sont prioritaires sur le titre et la description : la zone de tracé ne disparaît jamais et ne déborde jamais,
les séries / parts sont réellement dessinées (oracle : géométrie rendue des marques SVG dans Chromium, pas le rectangle publié). Les textes
trop gros sont réduits (lignes), puis masqués dans le rendu seulement (modèle intact) et réapparaissent quand la place revient."""
import json
import os
from pathlib import Path

from test_p5_batch3_clipboard import app, trame, save  # noqa: F401
from test_p10_01_composants_graphiques import creer, graphe, element, cliquer
from test_p10_01_correctifs_d1_d10 import modifier_el
from test_p6_batch02_textes import capture

MESURES = Path(os.environ.get('TRAME_P6_AUDIT_DIR', '.')) / 'mesures_d7.jsonl'

POSER = """async ([id, specs]) => {
  const p = await (await fetch('api/projets/' + id)).json(), U = DeckMaker.utils;
  p.slides[0].elements = specs.map(s => {
    const e = U.createElement('chart', { name: s.eid });
    e.elementId = s.eid; e.bindings = [];
    e.layout = { x: s.x / 960, y: s.y / 540, width: s.w / 960, height: s.h / 540, rotation: 0 };
    if (s.kind === 'pie' || s.kind === 'doughnut') {
      e.content = { chartType: s.kind, xKind: 'category', series: [], slices: [['p1', 'Actions', 50], ['p2', 'Obligations', 30], ['p3', 'Monétaire', 20]].map(q => ({ sliceKey: q[0], label: q[1], value: q[2], bindingId: null })) };
      delete e.style.seriesStyles;
      e.style.sliceStyles = { p1: { color: '#2A78D6' }, p2: { color: '#1BAF7A' }, p3: { color: '#EDA100' } };
      e.style.pie = { holeRatio: s.kind === 'doughnut' ? 0.5 : 0 };
    } else {
      e.content = { chartType: s.kind, xKind: 'category', series: [
        { seriesKey: 's1', label: 'Fonds A', bindingId: null, cachedPoints: [10, 14, 12, 16].map((v, i) => ({ x: 'T' + (i + 1), y: v })) },
        { seriesKey: 's2', label: 'Fonds B', bindingId: null, cachedPoints: [6, 8, 11, 9].map((v, i) => ({ x: 'T' + (i + 1), y: v })) }] };
      e.style.seriesStyles = { s1: { color: '#2A78D6', lineWidthPt: 2, showMarkers: false }, s2: { color: '#1BAF7A', lineWidthPt: 2, showMarkers: false } };
    }
    Object.assign(e.style, s.style);
    return e; });
  const r = await fetch('api/projets/' + id, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ projet: p, auteur: 'Test', base: p.trame.revision }) });
  if (!r.ok) throw Error(await r.text()); }"""

GEO = """eid => {
  const root = document.querySelector('.dm-workspace-slide [data-dm-element-id="' + eid + '"] svg'); if (!root) return null;
  const sr = root.getBoundingClientRect(), fr = JSON.parse(root.getAttribute('data-chart-parts') || '{}');
  const marks = [...root.querySelectorAll('[data-chart-part="series"], [data-chart-part="slice"]')].map(n => n.getBoundingClientRect())
    .filter(r => r.width > 1.5 && r.height > 1.5);
  const inside = marks.filter(r => r.left >= sr.left - 1 && r.top >= sr.top - 1 && r.right <= sr.right + 1 && r.bottom <= sr.bottom + 1);
  const pl = fr.plot ? [sr.left + fr.plot[0] * sr.width, sr.top + fr.plot[1] * sr.height, sr.left + (fr.plot[0] + fr.plot[2]) * sr.width, sr.top + (fr.plot[1] + fr.plot[3]) * sr.height] : null;
  const txt = k => { const g = root.querySelector('[data-chart-part="' + k + '"]'); return g ? [...g.querySelectorAll('text')].length : 0; };
  return { svg: [sr.left, sr.top, sr.right, sr.bottom], plot: pl, marques: marques = marks.length, dedans: inside.length, hidden: root.getAttribute('data-texts-hidden') || '',
           titre: txt('title'), description: txt('description'), tronque: !!root.querySelector('[data-text-truncated]') }; }""".replace('marques: marques = marks.length', 'marques: marks.length')

SCENARIOS = [
    ('colonnes_240x200_18_12', 'column', 240, 200, 18, 12, False), ('colonnes_240x200_40_35', 'column', 240, 200, 40, 35, False),
    ('colonnes_120x100_30_35', 'column', 120, 100, 30, 35, True), ('colonnes_120x100_20_40', 'column', 120, 100, 20, 40, True),
    ('anneau_120x100_35_45', 'doughnut', 120, 100, 35, 45, True), ('anneau_240x200_18_150', 'doughnut', 240, 200, 18, 150, True)]


def style(titre, desc, ts, ds):
    st = {'showLegend': False}
    if titre:
        st.update(title='Titre de test', showTitle=True, titleStyle={'fontSizePt': ts})
    if desc:
        st['description'] = {'show': True, 'text': 'Description de test assez longue pour plusieurs lignes', 'position': 'bottom', 'style': {'fontSizePt': ds}}
    return st


def poser(page, pid, specs):
    for k, s in enumerate(specs):
        s['x'], s['y'] = 4 + (k % 3) * 256, 4 + (k // 3) * 212   # cellules fixes : aucun chevauchement entre graphiques
    page.evaluate(POSER, [pid, specs])
    page.reload()
    page.wait_for_selector('.dm-workspace-slide svg')


def exploitable(g, kind):
    """Oracle : les marques sont dessinées dans le graphique ET la zone de tracé a une taille réelle, dans le graphique."""
    sv, pl = g['svg'], g['plot']
    w, h = sv[2] - sv[0], sv[3] - sv[1]
    problemes = []
    if not pl:
        return ['zone de tracé absente']
    if not (pl[0] >= sv[0] - 1 and pl[1] >= sv[1] - 1 and pl[2] <= sv[2] + 1 and pl[3] <= sv[3] + 1):
        problemes.append('zone de tracé hors du graphique')
    if pl[2] - pl[0] < 0.2 * w or pl[3] - pl[1] < 0.2 * h:
        problemes.append('zone de tracé trop petite')
    attendu = 3 if kind in ('pie', 'doughnut') else 4
    if g['dedans'] < attendu or g['dedans'] != g['marques']:
        problemes.append(f"marques dessinées {g['dedans']}/{g['marques']} (attendu au moins {attendu}, toutes dans le graphique)")
    return problemes


def journal(nom, g, pb):
    try:
        with open(MESURES, 'a', encoding='utf-8') as f:
            f.write(json.dumps({'scenario': nom, 'geo': g, 'problemes': pb}, ensure_ascii=False) + '\n')
    except OSError:
        pass


def test_d7_quatre_scenarios_du_contre_audit_et_graphiques_normaux(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.2, h=.2)])
    echecs = []
    for debut in range(0, len(SCENARIOS), 3):
        lot = SCENARIOS[debut:debut + 3]
        poser(page, pid, [{'eid': f'e{debut + i}', 'kind': k, 'w': w, 'h': h, 'style': style(True, True, ts, ds)} for i, (n, k, w, h, ts, ds, _) in enumerate(lot)])
        for i, (n, k, w, h, ts, ds, defaillant) in enumerate(lot):
            g = page.evaluate(GEO, f'e{debut + i}')
            pb = exploitable(g, k)
            journal(n, g, pb)
            if pb:
                echecs.append((n, pb, g['hidden']))
        capture(page, f'D7-scenarios-lot{debut // 3 + 1}')
    assert not echecs, echecs


def test_d7_types_et_combinaisons_titre_seul_description_seule(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.2, h=.2)])
    echecs = []
    specs = []
    for kind in ('column', 'line', 'pie', 'doughnut'):
        for (titre, desc) in ((True, False), (False, True), (True, True)):
            specs.append({'eid': f'{kind}_{int(titre)}{int(desc)}', 'kind': kind, 'w': 150, 'h': 110, 'style': style(titre, desc, 28, 30)})
    for debut in range(0, len(specs), 6):
        lot = specs[debut:debut + 6]
        poser(page, pid, lot)
        for s in lot:
            g = page.evaluate(GEO, s['eid'])
            pb = exploitable(g, s['kind'])
            journal(s['eid'], g, pb)
            if pb:
                echecs.append((s['eid'], pb))
    assert not echecs, echecs


def test_d7_reduction_agrandissement_reapparition_modele_intact_undo_f5(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.2, h=.2)])
    st = style(True, True, 30, 35)
    poser(page, pid, [{'eid': 'r1', 'kind': 'column', 'x': 4, 'y': 4, 'w': 120, 'h': 100, 'style': st}])
    petit = page.evaluate(GEO, 'r1')
    assert not exploitable(petit, 'column'), exploitable(petit, 'column')
    assert petit['hidden'] and (petit['description'] == 0 or petit['titre'] == 0 or petit['tronque'])            # texte réduit ou masqué temporairement
    avant = element(page, pid, 'r1')
    assert avant['style']['description']['text'].startswith('Description') and avant['style']['description']['show'] is True and avant['style']['showTitle'] is True
    # agrandissement : les textes réapparaissent automatiquement (même modèle)
    modifier_el(page, pid, 'r1', "e.layout.width = 480 / 960; e.layout.height = 360 / 540;")
    grand = page.evaluate(GEO, 'r1')
    journal('reapparition_grand', grand, exploitable(grand, 'column'))
    assert not exploitable(grand, 'column') and grand['titre'] >= 1 and grand['description'] >= 1 and not grand['hidden']
    apres = element(page, pid, 'r1')
    assert apres['style']['description'] == avant['style']['description'] and apres['style']['title'] == avant['style']['title']   # modèle intact
    # réduction : à nouveau exploitable ; Undo/Redo ; F5
    modifier_el(page, pid, 'r1', "e.layout.width = 120 / 960; e.layout.height = 100 / 540;")
    assert not exploitable(page.evaluate(GEO, 'r1'), 'column')
    page.keyboard.press('Control+z')
    page.keyboard.press('Control+y')
    assert element(page, pid, 'r1')['style']['description'] == avant['style']['description']
    page.reload()
    page.wait_for_selector('.dm-workspace-slide svg')
    f5 = page.evaluate(GEO, 'r1')
    assert not exploitable(f5, 'column'), exploitable(f5, 'column')
    assert element(page, pid, 'r1')['style']['description'] == avant['style']['description']


def test_d7_graphique_sans_textes_inchange_et_plot_manuel_respecte(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.2, h=.2)])
    sans = {'showLegend': False}
    manuel = dict(style(True, True, 20, 30), layout={'plot': {'x': 0.1, 'y': 0.1, 'w': 0.8, 'h': 0.6}})
    poser(page, pid, [{'eid': 'n1', 'kind': 'column', 'w': 240, 'h': 200, 'style': sans}, {'eid': 'n2', 'kind': 'column', 'w': 120, 'h': 100, 'style': manuel}])
    g1, g2 = page.evaluate(GEO, 'n1'), page.evaluate(GEO, 'n2')
    assert not exploitable(g1, 'column') and not g1['hidden']
    fr = element(page, pid, 'n2')['style']['layout']['plot']
    assert fr == {'x': 0.1, 'y': 0.1, 'w': 0.8, 'h': 0.6}                                                     # position manuelle de la Plot Area intacte
    sv, pl = g2['svg'], g2['plot']
    assert abs((pl[0] - sv[0]) / (sv[2] - sv[0]) - 0.1) < 0.01 and abs((pl[3] - pl[1]) / (sv[3] - sv[1]) - 0.6) < 0.01
