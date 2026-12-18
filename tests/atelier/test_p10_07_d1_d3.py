"""P10-07 correctifs finaux — D1 : une grande légende ne fait JAMAIS disparaître les données (zone de tracé exploitable, marques SVG réellement
dessinées ; modèle et police intacts ; réapparition à l'agrandissement) ; D2 : la police EFFECTIVE de la légende (legendStyle.fontFamily ||
style.fontFamily || défaut) sert au rendu ET à la mesure : aucun libellé ne dépasse du graphique. Données synthétiques."""
import json

from test_p5_batch3_clipboard import app, trame, save  # noqa: F401
from test_p10_01_composants_graphiques import creer, graphe, element
from test_p10_01_correctifs_d1_d10 import modifier_el
from test_p6_batch02_textes import capture
from test_p10_06_workspace import onglet, bouton, cliquer  # noqa: F401
from test_p10_06_d7_zone_de_trace import GEO, exploitable

DEBORDE = """() => { const s = document.querySelector('.dm-workspace-slide [data-dm-element-id="ga"] svg'), sr = s.getBoundingClientRect();
  return [...s.querySelectorAll('[data-legend-key]')].map(t => { const r = t.getBoundingClientRect();
    return { cle: t.getAttribute('data-legend-key'), g: r.left - sr.left, d: r.right - sr.right, h: r.top - sr.top, b: r.bottom - sr.bottom, w: r.width }; }); }"""


def regler(page, pid, w, h, kind='column', legende=None, pos='bottom', style_extra='', series=None):
    js = f"e.layout.width = {w} / 960; e.layout.height = {h} / 540; e.style.showLegend = true; e.style.legendPosition = '{pos}';"
    if legende is not None:
        js += f" e.style.legendStyle = {json.dumps(legende)};"
    if series:
        for i, nom in enumerate(series):
            js += f" if (e.content.series[{i}]) e.content.series[{i}].label = {json.dumps(nom)};"
    page.evaluate("() => 0")
    modifier_el(page, pid, 'ga', js + style_extra)


def test_d1_grande_legende_ne_fait_pas_disparaitre_les_donnees(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.3, h=.3)])
    echecs = []
    cas = [(240, 160, 40), (120, 100, 30), (240, 160, 20), (480, 270, 60)]
    for kind in ('column', 'line'):
        for (w, h, taille) in cas:
            for pos in ('top', 'bottom', 'left', 'right'):
                modifier_el(page, pid, 'ga', f"e.content.chartType = '{kind}'; e.layout.width = {w} / 960; e.layout.height = {h} / 540; e.style.showLegend = true;"
                                             f" e.style.legendPosition = '{pos}'; e.style.legendStyle = {{ fontSizePt: {taille} }};"
                                             " e.content.series[0].label = 'Allocation stratégique long terme'; e.content.series[1].label = 'Fonds B';")
                g = page.evaluate(GEO, 'ga')
                pb = exploitable(g, kind)
                if pb:
                    echecs.append((kind, w, h, taille, pos, pb, g['hidden']))
                st = element(page, pid, 'ga')
                assert st['style']['legendStyle'] == {'fontSizePt': taille} and st['content']['series'][0]['label'] == 'Allocation stratégique long terme'   # modèle intact
    capture(page, 'P10-07-D1-grandes-legendes')
    assert not echecs, echecs


def test_d1_camembert_anneau_petit_agrandissement_masquage(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', kind='doughnut', w=.3, h=.3)])
    for w, h, taille in ((240, 160, 40), (120, 100, 30)):
        for pos in ('top', 'bottom', 'left', 'right'):
            regler(page, pid, w, h, legende={'fontSizePt': taille}, pos=pos)
            g = page.evaluate(GEO, 'ga')
            assert not exploitable(g, 'doughnut'), (w, pos, exploitable(g, 'doughnut'), g['hidden'])
    # réduction -> légende réduite / masquée dans le rendu seulement ; agrandissement -> légende retrouvée intacte
    creer(page, pid, [graphe('ga', w=.3, h=.3)])
    regler(page, pid, 120, 100, legende={'fontSizePt': 30, 'bold': True}, pos='bottom')
    petit = page.evaluate(GEO, 'ga')
    assert not exploitable(petit, 'column')
    avant = element(page, pid, 'ga')
    regler(page, pid, 600, 360, legende={'fontSizePt': 30, 'bold': True}, pos='bottom')
    grand = page.evaluate(GEO, 'ga')
    assert not exploitable(grand, 'column') and 'legend' not in grand['hidden']
    assert len(page.evaluate(DEBORDE)) == 2                                                  # les deux entrées sont revenues
    st = element(page, pid, 'ga')['style']
    assert st['legendStyle'] == avant['style']['legendStyle'] and st['showLegend'] is True and st['legendPosition'] == 'bottom'
    # masquage puis réactivation : contenu et style retrouvés
    modifier_el(page, pid, 'ga', "e.style.showLegend = false;")
    assert page.locator('.dm-workspace-slide [data-dm-element-id="ga"] [data-chart-part="legend"]').count() == 0
    modifier_el(page, pid, 'ga', "e.style.showLegend = true;")
    assert len(page.evaluate(DEBORDE)) == 2 and element(page, pid, 'ga')['style']['legendStyle'] == avant['style']['legendStyle']


def test_d1_noms_longs_plusieurs_series_grande_police(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.3, h=.3)])
    longs = ['Allocation stratégique long terme multi-actifs internationale', 'W' * 50]
    for w, h in ((240, 160), (120, 100)):
        for pos in ('bottom', 'right'):
            regler(page, pid, w, h, legende={'fontSizePt': 24, 'bold': True}, pos=pos, series=longs)
            g = page.evaluate(GEO, 'ga')
            assert not exploitable(g, 'column'), (w, h, pos, exploitable(g, 'column'))
            assert [s['label'] for s in element(page, pid, 'ga')['content']['series']] == longs     # nom complet conservé


def test_d2_police_effective_mesure_et_rendu(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.3, h=.3)])
    etroits = ['i' * 3 + 'l' * 30, 'Fonds B']
    echecs = []
    for police_graphe, police_legende, extra in (('Courier New', None, {}), ('Courier New', 'Arial', {}), ('Arial', None, {}), ('Calibri', None, {}),
                                                 ('Courier New', None, {'bold': True, 'italic': True}), ('Georgia', 'Courier New', {}), (None, None, {})):
        ls = dict(extra)
        if police_legende:
            ls['fontFamily'] = police_legende
        for pos in ('right', 'bottom', 'left'):
            modifier_el(page, pid, 'ga', (f"e.style.fontFamily = {json.dumps(police_graphe)};" if police_graphe else "delete e.style.fontFamily;") +
                        f" e.layout.width = 240 / 960; e.layout.height = 200 / 540; e.style.showLegend = true; e.style.legendPosition = '{pos}';" +
                        (f" e.style.legendStyle = {json.dumps(ls)};" if ls else " delete e.style.legendStyle;") +
                        f" e.content.series[0].label = {json.dumps(etroits[0])}; e.content.series[1].label = {json.dumps(etroits[1])};")
            for m in page.evaluate(DEBORDE):
                if m['g'] < -1 or m['d'] > 1:
                    echecs.append((police_graphe, police_legende, extra, pos, m))
            assert element(page, pid, 'ga')['content']['series'][0]['label'] == etroits[0]
    assert not echecs, echecs


def test_d2_reproduction_contre_audit_monospace_legende_a_droite(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.3, h=.3)])
    modifier_el(page, pid, 'ga', "e.style.fontFamily = 'monospace'; e.layout.width = 240 / 960; e.layout.height = 200 / 540; e.style.showLegend = true;"
                                 " e.style.legendPosition = 'right'; delete e.style.legendStyle;"
                                 " e.content.series[0].label = 'iiiiiiiiiiiiiiiiiiiiiiiiiiiiiiiiiiiiiiii'; e.content.series[1].label = 'llllllllllllllllllllllllllllll';")
    r = page.evaluate(DEBORDE)
    capture(page, 'P10-07-D2-monospace-droite')
    assert r and all(m['d'] <= 1 and m['g'] >= -1 for m in r), r
    # changement de police après création
    modifier_el(page, pid, 'ga', "e.style.fontFamily = 'Georgia';")
    assert all(m['d'] <= 1 for m in page.evaluate(DEBORDE))
    modifier_el(page, pid, 'ga', "e.style.fontFamily = 'Courier New'; e.style.legendStyle = { italic: true, bold: true };")
    assert all(m['d'] <= 1 for m in page.evaluate(DEBORDE))
    # nom complet disponible : infobulle (libellé coupé) et modèle
    lib = page.evaluate("() => [...document.querySelectorAll('.dm-workspace-slide [data-dm-element-id=\"ga\"] [data-legend-key]')].map(t => [t.textContent, (t.querySelector('title') || {}).textContent || null])")
    labels = [s['label'] for s in element(page, pid, 'ga')['content']['series']]
    for (texte, titre), nom in zip(lib, labels):
        assert titre is None or titre == nom


def test_d1_cas_exacts_du_contre_audit_captures_et_mesures(app):  # noqa: F811
    """Les deux cas reproduits par le contre-audit (V85 : 8 colonnes, V86 : 0) : capture et nombre de colonnes réellement dessinées."""
    import os
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.3, h=.3)])
    mesures = {}
    for nom, (w, h, taille) in {'240x160_legende40': (240, 160, 40), '120x100_legende30': (120, 100, 30)}.items():
        regler(page, pid, w, h, legende={'fontSizePt': taille}, pos='bottom')
        g = page.evaluate(GEO, 'ga')
        mesures[nom] = {'colonnes_dessinees': g['dedans'], 'marques': g['marques'], 'plot': g['plot'], 'svg': g['svg'], 'masques': g['hidden'],
                        'alerte': page.locator('.dm-workspace-slide [data-dm-element-id="ga"] [data-legend-overflow]').count()}
        capture(page, f'P10-07-D1-{nom}')
    try:
        with open(os.path.join(os.environ.get('TRAME_P6_AUDIT_DIR', '.'), 'mesures_d1_cas_exacts.json'), 'w', encoding='utf-8') as f:
            json.dump(mesures, f, indent=1)
    except OSError:
        pass
    for nom, m in mesures.items():
        assert m['colonnes_dessinees'] == 8 and m['alerte'] == 1, (nom, m)                    # 8 colonnes, légende coupée / masquée et SIGNALÉE
