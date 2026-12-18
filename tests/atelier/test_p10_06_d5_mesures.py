"""P10-06 D5 — débordement des textes : largeurs MESURÉES (police effective) au lieu de n × 0,54 em. Oracle indépendant : la géométrie réelle
des <text> SVG rendus par Chromium (getBoundingClientRect), jamais le calcul du moteur. Données synthétiques.

Tolérance : 1,5 % de la largeur du texte + 2 px (crénage, hinting, arrondis des métriques typographiques)."""
import itertools
import json
import os
from pathlib import Path

from playwright.sync_api import expect

from test_p5_batch3_clipboard import app, trame, save  # noqa: F401
from test_p10_01_composants_graphiques import creer, graphe, element, cliquer
from test_p10_01_correctifs_d1_d10 import modifier_el
from test_p6_batch02_textes import capture

MESURES = Path(os.environ.get('TRAME_P6_AUDIT_DIR', '.')) / 'mesures_d5.jsonl'
SLIDE = (960.0, 540.0)

POSER = """async ([id, specs]) => {
  const p = await (await fetch('api/projets/' + id)).json(), U = DeckMaker.utils;
  p.slides[0].elements = specs.map(s => {
    const e = U.createElement('chart', { name: s.eid });
    e.elementId = s.eid; e.bindings = [];
    e.content = { chartType: 'column', xKind: 'category', series: [
      { seriesKey: 's1', label: 'Fonds A', bindingId: null, cachedPoints: [10, 14, 12, 16].map((v, i) => ({ x: 'T' + (i + 1), y: v })) },
      { seriesKey: 's2', label: 'Fonds B', bindingId: null, cachedPoints: [6, 8, 11, 9].map((v, i) => ({ x: 'T' + (i + 1), y: v })) }] };
    e.style.seriesStyles = { s1: { color: '#2A78D6', lineWidthPt: 2, showMarkers: false }, s2: { color: '#1BAF7A', lineWidthPt: 2, showMarkers: false } };
    e.layout = { x: s.x / 960, y: s.y / 540, width: s.w / 960, height: s.h / 540, rotation: 0 };
    Object.assign(e.style, s.style);
    return e; });
  const r = await fetch('api/projets/' + id, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ projet: p, auteur: 'Test', base: p.trame.revision }) });
  if (!r.ok) throw Error(await r.text()); }"""

GEO = """eid => {
  const root = document.querySelector('.dm-workspace-slide [data-dm-element-id="' + eid + '"] svg'); if (!root) return null;
  const sr = root.getBoundingClientRect(), fr = JSON.parse(root.getAttribute('data-chart-parts') || '{}');
  const out = { svg: [sr.left, sr.top, sr.right, sr.bottom], hidden: root.getAttribute('data-texts-hidden') || '', parts: {} };
  for (const k of ['title', 'description']) {
    const g = root.querySelector('[data-chart-part="' + k + '"]'); if (!g) continue;
    const ts = [...g.querySelectorAll('text')].map(t => t.getBoundingClientRect());
    const u = ts.length ? ts.reduce((a, r) => [Math.min(a[0], r.left), Math.min(a[1], r.top), Math.max(a[2], r.right), Math.max(a[3], r.bottom)], [1e9, 1e9, -1e9, -1e9]) : null;
    const f = fr[k]; const cs = ts.length ? getComputedStyle(g.querySelector('text')) : null;
    out.parts[k] = { texte: u, publie: f ? [sr.left + f[0] * sr.width, sr.top + f[1] * sr.height, sr.left + (f[0] + f[2]) * sr.width, sr.top + (f[1] + f[3]) * sr.height] : null,
                     tronque: g.getAttribute('data-text-truncated'), famille: cs && cs.fontFamily, poids: cs && cs.fontWeight, style: cs && cs.fontStyle, nb: ts.length };
  }
  return out; }"""

TEXTES = {'W': 'WWWWWWWWWWWWWWWWWWWWWWWWWWWWWW', 'i': 'iiiiiiiiiiiiiiiiiiiiiiiiiiiiii llllllllll', 'Ml': 'MMMMMMMM llllllll MMMM',
          'accents': 'Éléphant à côté d’Étienne : œuvre déjà très élevée', 'long': 'Anticonstitutionnellement-extraordinairement-sesquipedalien',
          'lignes': 'Ligne un\nLigne deux plus longue que la première\nLigne trois'}
POLICES = [None, 'Arial', 'Courier New', 'Times New Roman', 'Verdana']
ALIGN = ['left', 'center', 'right']
POS = ['top', 'bottom', 'left', 'right']


def variantes(w, h, n=None):
    out = []
    for i, ((cle, texte), police) in enumerate(itertools.product(TEXTES.items(), POLICES)):
        ts = {'fontSizePt': [9, 14, 22][i % 3], 'bold': bool(i % 2), 'italic': bool((i // 2) % 2), 'align': ALIGN[i % 3]}
        if police:
            ts['fontFamily'] = police
        ds = dict(ts, fontSizePt=[9, 12, 18][i % 3], bold=not bool(i % 2), align=ALIGN[(i + 1) % 3])
        style = {'title': texte.split('\n')[0], 'showTitle': True, 'titleStyle': ts, 'titlePosition': POS[i % 4],
                 'description': {'show': True, 'text': texte, 'position': POS[(i + 1) % 4], 'style': ds}}
        if i % 5 == 4:   # position manuelle de la description, près du bord
            style['description'].pop('position')
            style['layout'] = {'description': {'x': 0.6, 'y': 0.8, 'w': 0.4, 'h': 0.2}}
        out.append({'eid': f'v{i}', 'w': w, 'h': h, 'style': style, 'cle': cle, 'police': police, 'i': i})
    return out[:n] if n else out


def poser(page, pid, specs, w, h):
    cols, rows = max(1, int(960 // (w + 8))), max(1, int(540 // (h + 8)))
    for k, s in enumerate(specs):
        s['x'] = 4 + (k % cols) * (w + 8)
        s['y'] = 4 + ((k // cols) % rows) * (h + 8)
    page.evaluate(POSER, [pid, specs])
    page.reload()
    page.wait_for_selector('.dm-workspace-slide svg')


def tol(b):
    return 2 + 0.015 * (b[2] - b[0])


def verifier(page, spec, hors):
    g = page.evaluate(GEO, spec['eid'])
    assert g is not None, spec['eid']
    sv = g['svg']
    for k, p in g['parts'].items():
        t = p['texte']
        if t is None:
            hors.append(('aucun texte', spec['eid'], k))
            continue
        e = tol(t)
        # 1. le texte rendu reste dans le graphique ; 2. le cadre publié le contient ; 3. police demandée conservée
        if not (t[0] >= sv[0] - e and t[1] >= sv[1] - e and t[2] <= sv[2] + e and t[3] <= sv[3] + e):
            hors.append(('hors du graphique', spec['eid'], k, [round(v, 1) for v in t], [round(v, 1) for v in sv]))
        pb = p['publie']
        if pb and not (t[0] >= pb[0] - e - 3 and t[2] <= pb[2] + e + 3 and t[1] >= pb[1] - e - 3 and t[3] <= pb[3] + e + 3):
            hors.append(('hors du cadre publié', spec['eid'], k, [round(v, 1) for v in t], [round(v, 1) for v in pb]))
        if spec['police']:
            if spec['police'].split()[0].lower() not in (p['famille'] or '').lower():
                hors.append(('police', spec['eid'], k, p['famille']))
    try:
        with open(MESURES, 'a', encoding='utf-8') as f:
            f.write(json.dumps({'eid': spec['eid'], 'cle': spec['cle'], 'police': spec['police'], 'geo': g}, ensure_ascii=False) + '\n')
    except OSError:
        pass


def test_d5_matrice_textes_polices_tailles(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.2, h=.2)])
    hors = []
    for (w, h) in ((240, 200), (120, 100), (480, 360)):
        specs = variantes(w, h)
        for debut in range(0, len(specs), 6 if w == 240 else 8 if w == 120 else 1):
            lot = specs[debut:debut + (6 if w == 240 else 8 if w == 120 else 1)]
            if w == 480 and debut % 6:
                continue   # grands graphiques : un échantillon (1 sur 6)
            poser(page, pid, lot, w, h)
            for s in lot:
                verifier(page, s, hors)
    assert not hors, hors[:12]


def test_d5_reproductions_du_contre_audit(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.2, h=.2)])
    cas = [
        {'eid': 'r1', 'style': {'title': 'W' * 30, 'showTitle': True, 'titleStyle': {'fontSizePt': 18}}},
        {'eid': 'r2', 'style': {'showTitle': False, 'description': {'show': True, 'text': 'WWWW WWWWWW WWW WWWWW', 'style': {'fontSizePt': 14}},
                                'layout': {'description': {'x': 0.05, 'y': 0.5, 'w': 0.3, 'h': 0.1}}}},
        {'eid': 'r3', 'style': {'showTitle': False, 'description': {'show': True, 'text': 'Texte démesuré', 'style': {'fontSizePt': 150}}}},
        {'eid': 'r4', 'style': {'title': 'Titre', 'showTitle': True, 'titleStyle': {'fontSizePt': 40},
                                'description': {'show': True, 'text': 'Description assez longue pour plusieurs lignes', 'position': 'bottom', 'style': {'fontSizePt': 35}}}},
    ]
    for c in cas:
        c['w'], c['h'], c['police'], c['cle'], c['i'] = 240, 200, None, 'repro', 0
    poser(page, pid, cas, 240, 200)
    hors = []
    for c in cas:
        verifier(page, c, hors)
    assert not hors, hors
    g1 = page.evaluate(GEO, 'r1')
    assert g1['parts']['title']['tronque'] == '1'                                                         # affichage coupé (« … »), signalé
    g4 = page.evaluate(GEO, 'r4')
    assert 'title' in g4['parts'] and 'description' in g4['parts'] or g4['hidden']
    capture(page, 'D5-reproductions')
    # texte enregistré intact
    p = save(page, pid)
    els = {e['elementId']: e for e in p['slides'][0]['elements']}
    assert els['r1']['style']['title'] == 'W' * 30 and els['r3']['style']['description']['text'] == 'Texte démesuré'
    assert els['r3']['style']['description']['style']['fontSizePt'] == 150                                # taille demandée conservée


def test_d5_ligne_plus_haute_que_le_graphique_composant_non_dessine_texte_conserve(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.2, h=.2)])
    spec = {'eid': 'h1', 'x': 4, 'y': 4, 'w': 240, 'h': 100, 'style': {'title': 'Titre', 'showTitle': True,
            'description': {'show': True, 'text': 'Description', 'style': {'fontSizePt': 90}}}}
    page.evaluate(POSER, [pid, [spec]])
    page.reload()
    page.wait_for_selector('.dm-workspace-slide svg')
    g = page.evaluate(GEO, 'h1')
    assert 'description' in g['hidden'] and 'description' not in g['parts']                                # comportement explicite
    assert 'title' in g['parts']
    # le texte reste dans le modèle et dans l'éditeur (zone de saisie ouverte par le ruban / modèle)
    assert element(page, pid, 'h1')['style']['description']['text'] == 'Description'


def test_d5_edition_undo_redo_f5_texte_complet(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', **dict(w=240 / 960, h=200 / 540))])
    modifier_el(page, pid, 'ga', "e.style.title = 'Titre'; e.style.showTitle = true; e.style.description = { show: true, text: 'Court' };")
    noeud = '.dm-workspace-slide [data-dm-element-id="ga"]'
    cliquer(page, 'ga', .5, .5)
    page.locator(f'{noeud} [data-chart-part="description"]').click()
    page.locator(f'{noeud} [data-chart-part="description"]').dblclick()
    long = 'WWW ' * 40
    champ = page.locator(f'{noeud} .dm-chart-text-edit')
    champ.fill(long.strip())
    champ.press('Control+Enter')
    spec = {'eid': 'ga', 'police': None, 'cle': 'edit'}
    hors = []
    verifier(page, spec, hors)
    assert not hors, hors
    st = element(page, pid, 'ga')['style']
    assert st['description']['text'] == long.strip(), (st.get('title'), st['description'])                    # texte complet conservé
    page.keyboard.press('Control+z')
    assert element(page, pid, 'ga')['style']['description']['text'] == 'Court'
    page.keyboard.press('Control+y')
    assert element(page, pid, 'ga')['style']['description']['text'] == long.strip()                       # Rétablir ; enregistré avant F5
    page.reload()
    page.wait_for_selector(f'{noeud} svg')
    assert element(page, pid, 'ga')['style']['description']['text'] == long.strip()
    verifier(page, spec, hors)
    assert not hors, hors
