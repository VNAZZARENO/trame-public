"""P10-08 — Étiquettes des données : bouton Étiquettes en deux parties (ruban Format) — ON/OFF qui ne touche que l'affichage, petite flèche
qui ouvre un menu compact reprenant TOUS les réglages de l'ancienne section Personnaliser › Textes (contenu, position, dernier point, taille,
couleur, format, décimales, réglages par série) avec les opérations existantes (ops07.setDataLabels). Rendu RÉEL vérifié (texte, taille,
couleur des étiquettes SVG), valeurs brutes intactes, Undo/Redo, F5, groupe, rétrocompatibilité, doublon de la sidebar retiré.
Données synthétiques."""
import json
import os
from pathlib import Path

from playwright.sync_api import expect

from test_p5_batch3_clipboard import app, trame, save  # noqa: F401
from test_p10_01_composants_graphiques import creer, graphe, element, cliquer, point
from test_p10_01_correctifs_d1_d10 import modifier_el
from test_p6_batch02_textes import capture
from test_p10_06_workspace import onglet, bouton, NOEUD, RUBAN
from test_p10_06_d7_zone_de_trace import GEO, exploitable

MENU = '.dm-workspace-menu:not(.dm-anim-sortie) .dm-workspace-labels-menu'   # un menu en cours de fermeture (animation) est ignoré
ETQ = f'{NOEUD} .dm-workspace-chart__datalabel'
REGLES = ("e.style.dataLabels = { show: true, position: 'below', content: 'value', format: { kind: 'currency', decimals: 2, currency: 'EUR' },"
          " fontSizePt: 13, color: '#AA3300', lastPointOnly: false }; e.style.seriesStyles.s2.dataLabels = { position: 'above' };")


def journal(nom, data):
    d = os.environ.get('TRAME_P6_AUDIT_DIR')
    if d:
        Path(d, nom + '.json').write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')


def ouvrir(page, eid='ga', double=False):
    if double:
        page.mouse.dblclick(*point(page, eid, .5, .5))
    else:
        cliquer(page, eid, .5, .5)
    onglet(page, 'Format')
    bouton(page, 'Étiquettes : options').click()
    expect(page.locator(MENU)).to_be_visible()
    return page.locator(MENU)


def menu_etiquettes(page, noeud_graphique):
    """Menu compact des étiquettes du graphique (ruban Format › petite flèche du bouton Étiquettes) ; utilisé par les anciens tests adaptés."""
    noeud_graphique.click()
    r = page.locator(RUBAN)
    r.get_by_role('tab', name='Format', exact=True).click()
    r.get_by_role('button', name='Étiquettes : options', exact=True).click()
    m = page.locator(MENU)
    expect(m).to_be_visible()
    return m


def champ(page, nom):
    return page.locator(MENU).get_by_label(nom, exact=True)


def etiquettes(page, eid='ga'):
    return page.evaluate("""eid => [...document.querySelectorAll('.dm-workspace-slide [data-dm-element-id="' + eid + '"] .dm-workspace-chart__datalabel')]
      .map(t => ({ texte: t.textContent.replace(/[\\u00a0\\u202f]/g, ' '), taille: t.getAttribute('font-size'), fill: getComputedStyle(t).fill }))""", eid)


def donnees(e):
    return json.dumps({'content': e['content'], 'bindings': e.get('bindings'), 'couleurs': {k: v.get('color') for k, v in (e['style'].get('seriesStyles') or {}).items()},
                       'parts': {k: v.get('color') for k, v in (e['style'].get('sliceStyles') or {}).items()}}, sort_keys=True)


def test_a_bouton_on_off_conserve_tous_les_reglages(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.6, h=.6)])
    modifier_el(page, pid, 'ga', REGLES)
    avant = element(page, pid, 'ga')
    n = len(etiquettes(page))
    assert n == 8
    cliquer(page, 'ga', .5, .5)
    onglet(page, 'Format')
    assert bouton(page, 'Étiquettes').get_attribute('aria-pressed') == 'true'
    assert bouton(page, 'Étiquettes : options').count() == 1 and bouton(page, 'Options des étiquettes').count() == 0
    bouton(page, 'Étiquettes').click()                                                               # OFF : affichage seul
    e = element(page, pid, 'ga')
    attendu = dict(avant['style']['dataLabels'], hideAll=True)                                       # D1 : interrupteur général, show conservé
    assert e['style']['dataLabels'] == attendu and e['style']['seriesStyles'] == avant['style']['seriesStyles']
    assert page.locator(ETQ).count() == 0 and donnees(e) == donnees(avant)
    cliquer(page, 'ga', .5, .5)
    onglet(page, 'Format')
    bouton(page, 'Étiquettes').click()                                                               # ON : tout est retrouvé
    e = element(page, pid, 'ga')
    assert e['style'] == avant['style'] and len(etiquettes(page)) == n
    page.keyboard.press('Control+z')
    assert element(page, pid, 'ga')['style']['dataLabels'].get('hideAll') is True and page.locator(ETQ).count() == 0
    page.keyboard.press('Control+y')
    assert element(page, pid, 'ga')['style'] == avant['style']
    page.reload()
    page.wait_for_selector(f'{NOEUD} svg')
    assert len(etiquettes(page)) == n and element(page, pid, 'ga')['style'] == avant['style']    # F5


def test_b_menu_compact_toutes_les_options_rendu_reel(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.6, h=.6)])
    avant = element(page, pid, 'ga')
    ouvrir(page)
    page.keyboard.press('Escape')
    assert element(page, pid, 'ga') == avant                                                        # ouvrir ne modifie rien
    ouvrir(page)
    for nom in ('Afficher les étiquettes', 'Contenu', 'Position', 'Dernier point seulement', 'Taille', 'Couleur', 'Couleur de la série',
                'Format des valeurs', 'Décimales', 'Fonds A : étiquettes', 'Fonds A : position', 'Fonds B : étiquettes', 'Fonds B : position'):
        assert champ(page, nom).count() == 1, nom
    assert champ(page, 'Contenu').is_disabled()                                                     # comme la sidebar : activer d'abord
    capture(page, 'P10-08-menu-clair-off')
    champ(page, 'Afficher les étiquettes').click()
    expect(champ(page, 'Contenu')).to_be_enabled()
    champ(page, 'Position').select_option('center')
    champ(page, 'Taille').fill('14')
    champ(page, 'Taille').press('Enter')
    champ(page, 'Couleur').fill('#AA3300')
    champ(page, 'Couleur').press('Enter')
    champ(page, 'Format des valeurs').select_option('percent')
    champ(page, 'Décimales').select_option('2')
    champ(page, 'Fonds B : étiquettes').select_option('false')
    champ(page, 'Fonds A : position').select_option('above')
    expect(page.locator(MENU)).to_be_visible()                                                      # le menu reste ouvert pendant les réglages
    b = page.locator(MENU).bounding_box()
    vp = page.viewport_size
    assert b['x'] >= 0 and b['y'] >= 0 and b['x'] + b['width'] <= vp['width'] and b['y'] + b['height'] <= vp['height']
    assert b['width'] > b['height'] * 1.2                                                           # menu horizontal, pas une sidebar
    capture(page, 'P10-08-menu-clair-reglages')
    page.evaluate("document.documentElement.setAttribute('data-theme', 'dark')")
    capture(page, 'P10-08-menu-sombre-reglages')
    sombre = page.evaluate("""() => { const m = document.querySelector('.dm-workspace-menu--labels'), s = m.querySelector('select');
      return { fond: getComputedStyle(m).backgroundColor, texte: getComputedStyle(m.querySelector('.dm-workspace-labels-menu__title')).color, champ: getComputedStyle(s).backgroundColor }; }""")
    page.evaluate("document.documentElement.removeAttribute('data-theme')")
    page.keyboard.press('Escape')
    expect(page.locator(MENU)).to_have_count(0)
    e = element(page, pid, 'ga')
    dl = e['style']['dataLabels']
    assert dl == {'show': True, 'position': 'center', 'content': 'value', 'format': {'kind': 'percent', 'decimals': 2, 'currency': None},
                  'fontSizePt': 14, 'color': '#AA3300', 'lastPointOnly': False}, dl
    assert e['style']['seriesStyles']['s2']['dataLabels'] == {'show': False} and e['style']['seriesStyles']['s1']['dataLabels'] == {'position': 'above'}
    assert donnees(e) == donnees(avant)                                                             # valeurs, liaisons, couleurs des séries intactes
    rendu = etiquettes(page)
    journal('p10_08_menu_rendu', {'dataLabels': dl, 'rendu': rendu, 'sombre': sombre})
    assert len(rendu) == 4                                                                          # série B masquée
    assert [r['texte'] for r in rendu] == ['10,00 %', '14,00 %', '12,00 %', '16,00 %']             # 10 (points de %) affiché 10,00 % : ni x100 ni /100
    assert all(r['fill'] == 'rgb(170, 51, 0)' and float(r['taille']) > 0 for r in rendu)
    assert sombre['fond'] != 'rgb(255, 255, 255)'
    # une action = une entrée d'historique
    page.keyboard.press('Control+z')
    assert element(page, pid, 'ga')['style']['seriesStyles']['s1'].get('dataLabels') is None
    page.keyboard.press('Control+z')
    assert element(page, pid, 'ga')['style']['seriesStyles']['s2'].get('dataLabels') is None
    page.keyboard.press('Control+z')
    assert element(page, pid, 'ga')['style']['dataLabels']['format']['decimals'] == 1
    page.keyboard.press('Control+y')
    page.keyboard.press('Control+y')
    page.keyboard.press('Control+y')
    assert element(page, pid, 'ga')['style']['dataLabels'] == dl


def test_c_contenu_dernier_point_et_courbe(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', kind='line', w=.6, h=.6)])
    avant = element(page, pid, 'ga')
    ouvrir(page)
    champ(page, 'Afficher les étiquettes').click()
    champ(page, 'Dernier point seulement').click()
    champ(page, 'Contenu').select_option('category')
    page.keyboard.press('Escape')
    rendu = etiquettes(page)
    assert [r['texte'] for r in rendu] == ['T4', 'T4'], rendu                                       # dernier point de chaque série, catégorie
    e = element(page, pid, 'ga')
    assert e['style']['dataLabels']['lastPointOnly'] is True and e['style']['dataLabels']['content'] == 'category' and donnees(e) == donnees(avant)
    ouvrir(page)
    assert [o.get_attribute('value') for o in champ(page, 'Contenu').locator('option').all()] == ['value', 'category']   # pas de % hors camembert


def test_d_camembert_anneau_contenus_positions_valeur_et_part(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', kind='doughnut', w=.5, h=.6)])
    avant = element(page, pid, 'ga')
    ouvrir(page)
    assert [o.get_attribute('value') for o in champ(page, 'Position').locator('option').all()] == ['auto', 'center', 'insideEnd', 'outsideEnd']
    assert [o.get_attribute('value') for o in champ(page, 'Contenu').locator('option').all()] == ['value', 'category', 'percent', 'categoryPercent']
    assert champ(page, 'Dernier point seulement').count() == 0 and page.locator(MENU).get_by_label('Actions : étiquettes').count() == 0
    assert champ(page, 'Couleur de la série').count() == 0 and champ(page, 'Automatique').count() == 1
    champ(page, 'Afficher les étiquettes').click()
    champ(page, 'Contenu').select_option('categoryPercent')
    capture(page, 'P10-08-menu-anneau')
    page.keyboard.press('Escape')
    rendu = [r['texte'] for r in etiquettes(page)]
    assert rendu == ['Actions 50 %', 'Obligations 30 %', 'Monétaire 20 %'], rendu                  # contribution au total
    ouvrir(page)
    champ(page, 'Contenu').select_option('value')
    champ(page, 'Format des valeurs').select_option('currency')
    page.keyboard.press('Escape')
    rendu = [r['texte'] for r in etiquettes(page)]
    assert rendu == ['50,0 €', '30,0 €', '20,0 €'], rendu                                          # valeur BRUTE de la part
    e = element(page, pid, 'ga')
    assert donnees(e) == donnees(avant) and [s['value'] for s in e['content']['slices']] == [50, 30, 20]


def test_e_position_historique_conservee_ancien_graphique_intact(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', kind='pie', w=.4, h=.5), graphe('gb', x=.5, w=.45, h=.5)])
    modifier_el(page, pid, 'ga', "e.style.dataLabels = { show: true, position: 'above', content: 'value', format: null, fontSizePt: null, color: null, lastPointOnly: false };")
    hist = element(page, pid, 'ga')
    ouvrir(page)
    assert champ(page, 'Position').input_value() == 'above'                                         # valeur historique affichée, non convertie
    page.keyboard.press('Escape')
    assert element(page, pid, 'ga') == hist
    ancien = element(page, pid, 'gb')
    assert 'dataLabels' not in ancien['style']
    ouvrir(page, 'gb')
    page.keyboard.press('Escape')
    assert element(page, pid, 'gb') == ancien                                                       # aucune propriété ajoutée à l'ancien graphique


def test_f_sidebar_sans_doublon_etiquettes(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.6, h=.6)])
    cliquer(page, 'ga', .5, .5)
    onglet(page, 'Accueil')
    bouton(page, 'Personnaliser').click()
    page.wait_for_selector('.dm-panel-customize')
    page.locator('.dm-panel-customize').get_by_role('tab', name='Textes').click()
    assert page.locator(".dm-panel-customize [data-dm-path^='style.dataLabels']").count() == 0
    assert page.locator(".dm-panel-customize [data-dm-path*='.dataLabels.']").count() == 0
    assert page.locator('.dm-panel-customize').get_by_text('Étiquettes de données', exact=True).count() == 0
    assert page.locator(".dm-panel-customize [data-dm-path='content.series.@s1.label']").count() == 1   # autres sections conservées


def test_g_graphique_regroupe_et_geometrie(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.3, h=.35, group='grp-1')])
    avant = element(page, pid, 'ga')
    cliquer(page, 'ga', .5, .5)                                                                     # 1er clic : le groupe
    page.mouse.dblclick(*point(page, 'ga', .5, .5))                                                 # membre seul (P8-06)
    onglet(page, 'Format')
    bouton(page, 'Étiquettes').click()
    bouton(page, 'Étiquettes : options').click()
    champ(page, 'Taille').fill('28')
    champ(page, 'Taille').press('Enter')
    page.keyboard.press('Escape')
    e = element(page, pid, 'ga')
    assert e['groupId'] == 'grp-1' and e['style']['dataLabels']['show'] is True and e['style']['dataLabels']['fontSizePt'] == 28
    assert donnees(e) == donnees(avant)
    g = page.evaluate(GEO, 'ga')
    assert not exploitable(g, 'column'), exploitable(g, 'column')                                   # grandes étiquettes : colonnes toujours dessinées
    capture(page, 'P10-08-petit-graphique-grandes-etiquettes')
    page.keyboard.press('Control+z')
    page.keyboard.press('Control+z')
    e = element(page, pid, 'ga')
    assert e['style'].get('dataLabels', {}).get('show') in (None, False) and e['groupId'] == 'grp-1'
