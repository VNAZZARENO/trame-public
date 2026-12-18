"""P10-06 dans le véritable Workspace : double-clic sur le titre / la description, mise en forme depuis le ruban,
ON/OFF et position (Format), nom technique dans le volet de sélection, Undo/Redo/F5, ancien graphique inchangé."""
from playwright.sync_api import expect

from test_p5_batch3_clipboard import app, trame, save  # noqa: F401
from test_p10_01_composants_graphiques import creer, graphe, element, cliquer
from test_p10_01_correctifs_d1_d10 import modifier_el
from test_p6_batch02_textes import capture

RUBAN = '.dm-workspace-ribbon'
NOEUD = '.dm-workspace-slide [data-dm-element-id="ga"]'
DESC = "e.style.title = 'Titre initial'; e.style.showTitle = true; e.style.description = { show: true, text: 'Description initiale' };"


def onglet(page, nom):
    page.locator(RUBAN).get_by_role('tab', name=nom, exact=True).click()


def bouton(page, nom):
    return page.locator(RUBAN).get_by_role('button', name=nom, exact=True)


def part(page, nom):
    return page.locator(f'{NOEUD} [data-chart-part="{nom}"]')


def cliquer_part(page, nom):
    cliquer(page, 'ga', .5, .5)
    part(page, nom).click()


def editer(page, nom, texte):
    cliquer_part(page, nom)
    part(page, nom).dblclick()
    champ = page.locator(f'{NOEUD} .dm-chart-text-edit')
    expect(champ).to_be_visible()
    champ.fill(texte)
    champ.press('Control+Enter' if nom == 'description' else 'Enter')
    expect(page.locator(f'{NOEUD} .dm-chart-text-edit')).to_have_count(0)


def test_a_b_double_clic_titre_et_description_undo_f5(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.6, h=.6)])
    modifier_el(page, pid, 'ga', DESC)
    avant = element(page, pid, 'ga')
    cliquer(page, 'ga', .5, .5)
    assert page.locator(f'{NOEUD} .dm-chart-text-edit').count() == 0               # un simple clic n'édite pas
    editer(page, 'title', 'Titre modifié')
    editer(page, 'description', 'Ligne 1\nLigne 2')
    apres = element(page, pid, 'ga')
    assert apres['style']['title'] == 'Titre modifié' and apres['style']['description']['text'] == 'Ligne 1\nLigne 2'
    assert apres['content'] == avant['content'] and apres['name'] == avant['name'] and apres['layout'] == avant['layout']
    assert apres.get('description') == avant.get('description')                      # description d'élément inchangée
    capture(page, 'P10-06-A-titre-description-edites')
    page.keyboard.press('Escape')
    page.keyboard.press('Control+z')
    page.keyboard.press('Control+z')
    assert element(page, pid, 'ga')['style']['title'] == 'Titre initial'
    page.keyboard.press('Control+y')
    page.keyboard.press('Control+y')
    assert element(page, pid, 'ga')['style']['title'] == 'Titre modifié'               # Rétablir ; l'enregistrement précède F5
    page.reload()
    page.wait_for_selector(f'{NOEUD} svg')
    f5 = element(page, pid, 'ga')
    assert f5['style']['title'] == 'Titre modifié' and f5['style']['description']['text'] == 'Ligne 1\nLigne 2'


def test_c_ruban_mise_en_forme(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.6, h=.6)])
    modifier_el(page, pid, 'ga', DESC)
    cliquer_part(page, 'description')
    onglet(page, 'Accueil')
    bouton(page, 'Gras').click()
    bouton(page, 'Italique').click()
    st = element(page, pid, 'ga')['style']
    d = st['description']
    assert d['style']['bold'] is True and d['style']['italic'] is True
    assert 'titleStyle' not in st                                                     # le titre n'est pas touché
    cliquer_part(page, 'title')
    bouton(page, 'Gras').click()
    st = element(page, pid, 'ga')['style']
    assert st['titleStyle']['bold'] is False                                          # titre gras par défaut : bascule
    assert st['description']['style']['bold'] is True
    capture(page, 'P10-06-C-mise-en-forme')


def test_d_on_off_et_position(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.6, h=.6)])
    modifier_el(page, pid, 'ga', DESC + " e.style.layout = { description: { x: .1, y: .8, w: .5, h: .1 }, legend: { x: .5, y: .9, w: .3, h: .08 } };")
    cliquer(page, 'ga', .5, .5)
    onglet(page, 'Format')
    bouton(page, 'Description').click()                                               # OFF
    d = element(page, pid, 'ga')['style']['description']
    assert d['show'] is False and d['text'] == 'Description initiale'
    assert part(page, 'description').count() == 0
    cliquer(page, 'ga', .5, .5)
    onglet(page, 'Format')
    bouton(page, 'Description').click()                                               # ON : texte conservé
    assert part(page, 'description').count() == 1
    cliquer(page, 'ga', .5, .5)
    onglet(page, 'Format')
    bouton(page, 'Description : position').click()
    page.get_by_role('menuitem', name='Gauche').click()
    st = element(page, pid, 'ga')['style']
    assert st['description']['position'] == 'left' and st['description']['text'] == 'Description initiale'
    assert 'description' not in st['layout'] and 'legend' in st['layout']             # arbitrage 4
    capture(page, 'P10-06-D-position-gauche')


def test_e_nom_technique_volet_de_selection(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.6, h=.6)])
    modifier_el(page, pid, 'ga', DESC)
    avant = element(page, pid, 'ga')
    page.get_by_role('button', name='Volet de sélection').first.click()
    page.locator('.dm-selpane__name').first.dblclick()
    champ = page.locator('.dm-selpane__rename')
    expect(champ).to_be_visible()
    champ.fill('Perf fonds')
    champ.press('Enter')
    apres = element(page, pid, 'ga')
    assert apres['name'] == 'Perf fonds'
    assert apres['style']['title'] == avant['style']['title'] and apres['style']['description'] == avant['style']['description']
    page.reload()
    page.wait_for_selector(f'{NOEUD} svg')
    assert element(page, pid, 'ga')['name'] == 'Perf fonds'


def test_f_ancien_graphique_et_doublons_sidebar(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.6, h=.6)])
    modifier_el(page, pid, 'ga', "e.style.title = 'Ancien'; e.style.showTitle = true;")
    avant = element(page, pid, 'ga')
    assert 'description' not in avant['style'] and part(page, 'description').count() == 0   # aucun ajout visible
    cliquer(page, 'ga', .5, .5)
    bouton(page, 'Personnaliser').click()
    page.locator('.dm-panel-customize [data-dm-section=texts]').click()
    assert page.locator(".dm-panel-customize [data-dm-path='style.title']").count() == 0
    assert page.locator(".dm-panel-customize [data-dm-path='style.showTitle']").count() == 0
    assert page.locator('.dm-panel-customize [data-dm-ident=name]').count() == 0
    assert element(page, pid, 'ga') == avant


def test_g_copier_coller_et_verrouille(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.4, h=.5)])
    modifier_el(page, pid, 'ga', DESC + " e.style.description.style = { italic: true }; e.style.titleStyle = { color: '#112233' };")
    cliquer(page, 'ga', .5, .5)
    page.keyboard.press('Control+c')
    page.keyboard.press('Control+v')
    p = save(page, pid)
    graphes = [e for s in p['slides'] for e in s['elements'] if e['kind'] == 'chart']
    assert len(graphes) == 2
    a, b = graphes
    assert a['style']['description'] == b['style']['description'] and a['style']['titleStyle'] == b['style']['titleStyle']
    assert a['elementId'] != b['elementId']
    # verrouillé : le texte et la mise en forme restent modifiables, la position prédéfinie est refusée
    modifier_el(page, pid, 'ga', "e.locked = true;")
    cliquer(page, 'ga', .5, .5)
    onglet(page, 'Format')
    bouton(page, 'Description : position').click()
    page.get_by_role('menuitem', name='Bas').click()
    assert 'position' not in element(page, pid, 'ga')['style']['description']
