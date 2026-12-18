"""P10-08 correctifs finaux — D1 : le bouton Étiquettes OFF masque TOUTES les étiquettes (séries explicitement « Afficher » comprises) sans
effacer aucun réglage ; ON les restaure ; anciens graphiques à activations individuelles intacts à l'ouverture. D3 : grandes étiquettes dans un
petit graphique masquées TEMPORAIREMENT dans le rendu (données visibles, modèle identique, alerte), restaurées dès que le graphique est agrandi ou
la taille réduite ; parité de la règle avec l'export Python. Nuage de points : scénario dédié. Rendu réel vérifié. Données synthétiques."""
import json

from playwright.sync_api import expect

from test_p5_batch3_clipboard import app, trame, save  # noqa: F401
from test_p10_01_composants_graphiques import creer, graphe, element, cliquer, noeud
from test_p10_01_correctifs_d1_d10 import modifier_el
from test_p6_batch02_textes import capture
from test_p10_06_workspace import onglet, bouton, RUBAN
from test_p10_06_d7_zone_de_trace import GEO, exploitable
from test_p10_08_etiquettes import MENU, champ, etiquettes, donnees, journal
from trame import export_graphiques as eg

TROIS = ("e.content.series.push({ seriesKey: 's3', label: 'Fonds C', bindingId: null, cachedPoints: [5, 7, 4, 6].map((v, i) => ({ x: 'T' + (i + 1), y: v })) });"
         " e.style.seriesStyles.s3 = { color: '#EDA100' };"
         " e.style.dataLabels = { show: true, position: 'above', content: 'value', format: { kind: 'currency', decimals: 1, currency: 'EUR' }, fontSizePt: 9, color: null, lastPointOnly: false };"
         " e.style.seriesStyles.s1.dataLabels = { show: true, position: 'center' }; e.style.seriesStyles.s2.dataLabels = { show: false };")


def par_serie(page, eid='ga'):
    """Nombre d'étiquettes dessinées par série (couleur de la série = couleur du texte en position extérieure)."""
    return len(etiquettes(page, eid))


def basculer(page, eid='ga'):
    cliquer(page, eid, .5, .5)
    onglet(page, 'Format')
    bouton(page, 'Étiquettes').click()


def test_d1_off_global_trois_series_on_restaure(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.6, h=.6)])
    modifier_el(page, pid, 'ga', TROIS)
    avant = element(page, pid, 'ga')
    assert par_serie(page) == 8                                                                   # A (Afficher) 4 + C (Comme le graphique) 4 ; B masquée
    cliquer(page, 'ga', .5, .5)
    onglet(page, 'Format')
    assert bouton(page, 'Étiquettes').get_attribute('aria-pressed') == 'true'
    bouton(page, 'Étiquettes').click()                                                            # OFF général
    off = element(page, pid, 'ga')
    assert page.locator('.dm-workspace-slide [data-dm-element-id="ga"] .dm-workspace-chart__datalabel').count() == 0
    assert off['style']['seriesStyles'] == avant['style']['seriesStyles'] and donnees(off) == donnees(avant)   # réglages individuels intacts
    assert {k: v for k, v in off['style']['dataLabels'].items() if k != 'hideAll'} == avant['style']['dataLabels'] and off['style']['dataLabels']['hideAll'] is True
    capture(page, 'P10-08-D1-off-global')
    page.reload()
    page.wait_for_selector('.dm-workspace-slide [data-dm-element-id="ga"] svg')
    assert par_serie(page) == 0 and element(page, pid, 'ga') == off                               # F5 : OFF conservé
    basculer(page)                                                                                # ON : A et C reviennent, B reste masquée
    assert element(page, pid, 'ga')['style'] == avant['style'] and par_serie(page) == 8
    page.keyboard.press('Control+z')
    assert par_serie(page) == 0
    page.keyboard.press('Control+y')
    assert par_serie(page) == 8 and element(page, pid, 'ga')['style'] == avant['style']
    journal('p10_08_d1_on_off', {'avant': avant['style']['dataLabels'], 'off': off['style']['dataLabels'], 'parSerie': {k: v.get('dataLabels') for k, v in off['style']['seriesStyles'].items()}})


def test_d1_ancien_graphique_activations_individuelles_et_anneau(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.45, h=.6), graphe('gp', kind='doughnut', x=.52, w=.4, h=.6)])
    # ancien graphique : réglage général éteint, série A activée individuellement (aucun hideAll) -> visible à l'ouverture
    modifier_el(page, pid, 'ga', "e.style.dataLabels = { show: false, position: 'auto', content: 'value', format: null, fontSizePt: null, color: null, lastPointOnly: false };"
                                 " e.style.seriesStyles.s1.dataLabels = { show: true };")
    modifier_el(page, pid, 'gp', "e.style.dataLabels = { show: true, position: 'auto', content: 'percent', format: null, fontSizePt: null, color: null, lastPointOnly: false };")
    ancien = element(page, pid, 'ga')
    assert par_serie(page) == 4 and 'hideAll' not in ancien['style']['dataLabels']
    cliquer(page, 'ga', .5, .5)
    onglet(page, 'Format')
    assert bouton(page, 'Étiquettes').get_attribute('aria-pressed') == 'true'                     # l'état affiché suit ce qui est dessiné
    bouton(page, 'Étiquettes').click()
    assert par_serie(page) == 0 and element(page, pid, 'ga')['style']['seriesStyles']['s1']['dataLabels'] == {'show': True}
    basculer(page)
    assert par_serie(page) == 4 and element(page, pid, 'ga')['style'] == ancien['style']
    # anneau
    assert len(etiquettes(page, 'gp')) == 3
    basculer(page, 'gp')
    assert len(etiquettes(page, 'gp')) == 0
    basculer(page, 'gp')
    assert [t['texte'] for t in etiquettes(page, 'gp')] == ['50 %', '30 %', '20 %']


SLIDE = "() => DeckMaker.workspace.render.slideSize()"


def decision_python(page, e):
    t = page.evaluate(SLIDE)
    return eg.etiquettes_masquees(e['style'], e['content'], e['layout']['width'] * t['widthPt'], e['layout']['height'] * t['heightPt'])


def masquees(page, eid='ga'):
    return 'labels' in (noeud(page, eid).locator('svg.dm-workspace-chart').get_attribute('data-texts-hidden') or '')


def test_d3_petit_graphique_masquage_temporaire_puis_restauration(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=120 / 960, h=100 / 540, x=.05, y=.05)])
    modifier_el(page, pid, 'ga', "e.content.series[0].cachedPoints = [12.5, -3.25, 8, 15.75].map((v, i) => ({ x: 'T' + (i + 1), y: v }));"
                                 " e.style.dataLabels = { show: true, position: 'above', content: 'value', format: { kind: 'currency', decimals: 2, currency: 'USD' }, fontSizePt: 28, color: '#AA3300', lastPointOnly: false };")
    avant = element(page, pid, 'ga')
    cliquer(page, 'ga', .5, .5)
    capture(page, 'P10-08-D3-petit-28pt-masque')
    assert par_serie(page) == 0 and masquees(page)                                                # masquées dans le rendu seulement
    assert noeud(page, 'ga').locator('[data-labels-overflow]').count() == 1                       # alerte portée par le graphique
    expect(page.locator('.dm-workspace-toast').filter(has_text='temporairement masquées')).to_have_count(1)
    g = page.evaluate(GEO, 'ga')
    assert not exploitable(g, 'column'), exploitable(g, 'column')                                 # colonnes dessinées
    assert element(page, pid, 'ga') == avant                                                      # modèle strictement identique
    assert decision_python(page, avant) is True                                                    # même décision à l'export
    # restauration automatique : agrandi
    modifier_el(page, pid, 'ga', "e.layout.width = 0.6; e.layout.height = 0.7;")
    assert par_serie(page) == 8 and not masquees(page) and decision_python(page, element(page, pid, 'ga')) is False
    capture(page, 'P10-08-D3-agrandi-restaure')
    # restauration automatique : graphique 240 x 160, 28 pt masquées puis taille réduite à 9 pt
    modifier_el(page, pid, 'ga', "e.layout.width = 240 / 960; e.layout.height = 160 / 540;")
    assert par_serie(page) == 0 and masquees(page) and decision_python(page, element(page, pid, 'ga')) is True
    modifier_el(page, pid, 'ga', "e.style.dataLabels.fontSizePt = 9;")
    assert par_serie(page) == 8 and not masquees(page) and decision_python(page, element(page, pid, 'ga')) is False
    capture(page, 'P10-08-D3-240x160-9pt-restaure')
    journal('p10_08_d3_decisions', {'120x100_28pt': 'masquées', 'agrandi_28pt': 'affichées', '240x160_28pt': 'masquées', '240x160_9pt': 'affichées',
                                    'valeurs': [p['y'] for p in avant['content']['series'][0]['cachedPoints']]})


def test_d3_types_et_graphique_normal(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('gc', kind='line', w=120 / 960, h=100 / 540, x=.02, y=.05), graphe('gb', kind='bar', w=120 / 960, h=100 / 540, x=.2, y=.05),
                      graphe('gn', w=.4, h=.5, x=.4, y=.05), graphe('gp', kind='pie', w=.3, h=.45, x=.05, y=.5)])
    for eid in ('gc', 'gb'):
        modifier_el(page, pid, eid, "e.style.dataLabels = { show: true, position: 'auto', content: 'value', format: null, fontSizePt: 28, color: null, lastPointOnly: false };")
    modifier_el(page, pid, 'gn', "e.style.dataLabels = { show: true, position: 'auto', content: 'value', format: null, fontSizePt: null, color: null, lastPointOnly: false };")
    modifier_el(page, pid, 'gp', "e.content.slices = [['p1', 'Actions', 90], ['p2', 'Obligations', 6], ['p3', 'Monétaire', 3], ['p4', 'Divers', 1]].map(q => ({ sliceKey: q[0], label: q[1], value: q[2], bindingId: null }));"
                                 " e.style.sliceStyles.p4 = { color: '#E87BA4' };"
                                 " e.style.dataLabels = { show: true, position: 'auto', content: 'categoryPercent', format: null, fontSizePt: null, color: null, lastPointOnly: false };")
    for eid, cache in (('gc', True), ('gb', True), ('gn', False), ('gp', False)):
        e = element(page, pid, eid)
        assert masquees(page, eid) is cache and decision_python(page, e) is cache, eid
    assert len(etiquettes(page, 'gn')) == 8 and len(etiquettes(page, 'gp')) == 4                  # graphique normal ; petites parts : pas de masquage pour un chevauchement mineur
    capture(page, 'P10-08-D3-types')


def test_d2_reimport_textes_et_couleurs_reellement_dessines(app, tmp_path):  # noqa: F811
    """PPTX synthétique (python-pptx) : série A au format « % » littéral 2 décimales en #AA3300, série B au format nombre 1 décimale en #445566 ;
    importé par le VRAI convertisseur puis dessiné dans le Workspace : textes et couleurs RÉELS par série."""
    from config import Settings
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData
    from pptx.dml.color import RGBColor
    from pptx.enum.chart import XL_CHART_TYPE
    from pptx.util import Pt
    from trame import conversion
    prs = Presentation()
    d = CategoryChartData()
    d.categories = ['T1', 'T2', 'T3', 'T4']
    d.add_series('Fonds A', (1.25, -2.5, 0, 3))
    d.add_series('Fonds B', (3.5, 0, -1.7, 2.2))
    g = prs.slides.add_slide(prs.slide_layouts[6]).shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Pt(20), Pt(20), Pt(400), Pt(260), d)
    g.name = 'D2'
    a, b = g.chart.plots[0].series
    for ser, coul in ((a, '2A78D6'), (b, '445566')):   # couleurs des séries
        ser.format.fill.solid()
        ser.format.fill.fore_color.rgb = RGBColor.from_string(coul)
    for ser, code, lie, coul in ((a, '0.00" %"', False, 'AA3300'), (b, 'General', True, '445566')):   # B : format lié à la source (= axe), couleur = sa série
        dl = ser.data_labels
        dl.show_value, dl.number_format, dl.number_format_is_linked = True, code, lie
        dl.font.size = Pt(10)
        dl.font.color.rgb = RGBColor.from_string(coul)
    f = tmp_path / 'd2_synthetique.pptx'
    prs.save(f)
    r = Settings(data_dir=tmp_path / 'data', dataloader_url='http://127.0.0.1:9/api', export_pptx=True)
    (r.data_dir / 'images').mkdir(parents=True, exist_ok=True)
    m, _ = conversion.convertir(r, f, None, f.name)
    imp = next(e for e in m['slides'][0]['elements'] if e['name'] == 'D2')
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.6, h=.6)])
    modifier_el(page, pid, 'ga', 'const r = ' + json.dumps({k: imp['style'].get(k) for k in ('dataLabels', 'seriesStyles', 'axisY')}) + '; Object.assign(e.style, r);'
                                 ' const v = ' + json.dumps([[p['y'] for p in s['cachedPoints']] for s in imp['content']['series']]) + ';'
                                 ' e.content.series.forEach((s, i) => s.cachedPoints.forEach((p, j) => { p.y = v[i][j]; }));')
    rendu = [dict(t, texte=t['texte'].replace('−', '-')) for t in etiquettes(page)]
    journal('p10_08_d2_rendu_reimport', {'importe': {k: imp['style'].get(k) for k in ('dataLabels', 'seriesStyles')}, 'rendu': rendu})
    assert [t['texte'] for t in rendu[:4]] == ['1,25 %', '-2,50 %', '0,00 %', '3,00 %'], rendu
    assert [t['texte'] for t in rendu[4:]] == ['3,5', '0,0', '-1,7', '2,2'], rendu                                  # B : nombre, pas de % hérité de A
    assert {t['fill'] for t in rendu[:4]} == {'rgb(170, 51, 0)'} and {t['fill'] for t in rendu[4:]} == {'rgb(68, 85, 102)'}   # couleurs propres
    assert [[p['y'] for p in s['cachedPoints']] for s in element(page, pid, 'ga')['content']['series']] == [[1.25, -2.5, 0, 3], [3.5, 0, -1.7, 2.2]]
    capture(page, 'P10-08-D2-reimport-rendu')


def test_nuage_de_points_etiquettes(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', kind='scatter', w=.6, h=.6)])
    avant = element(page, pid, 'ga')
    cliquer(page, 'ga', .5, .5)
    onglet(page, 'Format')
    bouton(page, 'Étiquettes : options').click()
    expect(page.locator(MENU)).to_be_visible()
    champ(page, 'Afficher les étiquettes').click()
    assert [o.get_attribute('value') for o in champ(page, 'Position').locator('option').all()] == ['auto', 'above', 'below', 'center', 'insideEnd', 'outsideEnd']
    assert [o.get_attribute('value') for o in champ(page, 'Contenu').locator('option').all()] == ['value', 'category']
    champ(page, 'Position').select_option('below')
    champ(page, 'Format des valeurs').select_option('number')
    champ(page, 'Décimales').select_option('2')
    champ(page, 'Taille').fill('12')
    champ(page, 'Taille').press('Enter')
    champ(page, 'Couleur').fill('#445566')
    champ(page, 'Couleur').press('Enter')
    page.keyboard.press('Escape')
    rendu = etiquettes(page)
    assert [r['texte'] for r in rendu] == ['2,00', '3,50', '2,50', '4,00', '1,00', '1,50', '3,00', '2,00'], rendu
    assert all(r['fill'] == 'rgb(68, 85, 102)' and r['taille'] == '12' for r in rendu)
    e = element(page, pid, 'ga')
    assert e['content'] == avant['content'] and e['style']['dataLabels']['position'] == 'below'   # coordonnées X / Y intactes
    capture(page, 'P10-08-nuage-etiquettes')
    basculer(page)
    assert par_serie(page) == 0
    journal('p10_08_nuage', {'dataLabels': e['style']['dataLabels'], 'rendu': rendu, 'points': [s['cachedPoints'] for s in e['content']['series']]})
