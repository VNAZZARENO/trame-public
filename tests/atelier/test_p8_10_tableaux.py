"""P8-10 — redimensionnement des tableaux et polices (8 - PHASE 8.md, BUG FEATURES N°10).

Vrai Workspace (serveur réel, DataLoader factice, données synthétiques), un seul Chromium.
A : le cadre choisi est conservé au relâchement (hauteur, largeur, diagonale, zoom, ruban), F5, Undo/Redo ; refus explicite
    d'un cadre physiquement trop petit, sans rien modifier.
"""
from playwright.sync_api import expect

from test_p5_batch3_clipboard import app, trame, save  # noqa: F401
from test_p6_batch02_fx import cell
from test_p6_batch03_return_trial import project

TEXTES = [['Fonds actions monde', 1.5, 'Note A'], ['Crédit court terme', -2.25, 'Note B'],
          ['Obligations', 3, 'Note C'], ['Monétaire', 0.5, 'Note D']]


def noeud(page, eid='t0'):
    return page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}']")


def tableau(page, pid, i=0):
    return project(page, pid)['slides'][0]['elements'][i]


def entier(page, eid='t0'):
    noeud(page, eid).locator('td').first.click()
    noeud(page, eid).locator('td').first.click(modifiers=['Alt'])                # cellules → tableau entier (TASK 12)


def geste(page, eid, d, dx, dy):
    """Glisse la poignée d et renvoie (cadre pendant le geste, cadre après relâchement), en px écran."""
    b = noeud(page, eid).locator(f".dm-workspace-handle[data-dir='{d}']").bounding_box()
    x, y = b['x'] + b['width'] / 2, b['y'] + b['height'] / 2
    page.mouse.move(x - 4, y - 4); page.mouse.move(x, y); page.mouse.down()
    page.mouse.move(x + dx, y + dy, steps=6)
    pendant = noeud(page, eid).bounding_box()
    page.mouse.up()
    page.wait_for_timeout(150)
    return pendant, noeud(page, eid).bounding_box()


def contenu(e):
    return {k: e[k] for k in ('content', 'bindings')}


def test_p8_10a_cadre_conserve_hauteur_largeur_diagonale_zoom_ruban_f5_historique(app):
    page, pid = app([{'rows': 4, 'cols': 3, 'values': TEXTES, 'link': True,
                      'layout': {'x': .1, 'y': .15, 'width': .5, 'height': .3, 'rotation': 0}}])
    save(page, pid); depart = tableau(page, pid)
    entier(page)
    # Hauteur visée entre le besoin « marges nulles » (4 × 13,95 pt) et « marges entières » (4 × 17,95 pt) : l'ancien
    # code réagrandissait le cadre au relâchement (capture du Markdown), le rendu compacté y tient sans rien couper.
    echelle = page.evaluate("() => document.querySelector('.dm-workspace-slide').getBoundingClientRect().width / 960")
    cible = 64 * echelle
    for d, dx, dy in (('s', 0, cible - noeud(page).bounding_box()['height']), ('e', -90, 0), ('se', -40, -2)):   # hauteur, largeur, diagonale
        avant = noeud(page).bounding_box()
        pendant, apres = geste(page, 't0', d, dx, dy)
        assert abs(apres['height'] - pendant['height']) < 1.5 and abs(apres['width'] - pendant['width']) < 1.5, (d, pendant, apres)
        if dy: assert apres['height'] < avant['height'] + dy / 2, d                     # réellement réduit, pas réagrandi
        if dx: assert apres['width'] < avant['width'] + dx / 2, d
    reduit = save(page, pid)['slides'][0]['elements'][0]
    assert reduit['layout']['height'] < depart['layout']['height'] and reduit['layout']['width'] < depart['layout']['width']
    assert contenu(reduit) == contenu(depart)                                            # données et liaison DataLoader intactes
    # zoom 200 % : même règle
    page.locator('select:has(option[value="fit"])').select_option('2')
    entier(page); pendant, apres = geste(page, 't0', 's', 0, -6)
    assert abs(apres['height'] - pendant['height']) < 1.5
    page.locator('select:has(option[value="fit"])').select_option('fit')
    zoome = save(page, pid)['slides'][0]['elements'][0]
    assert zoome['layout']['height'] < reduit['layout']['height']
    # champ « Hauteur (cm) » du ruban : valeur saisie conservée
    entier(page)
    champ = page.locator(".dm-workspace-ribbon input[aria-label='Hauteur (cm)']")
    for onglet in page.locator('.dm-workspace-ribbon__tabs [role=tab]').all():
        if champ.is_visible(): break
        onglet.click()
    champ.fill('3'); champ.press('Enter')
    ruban = save(page, pid)['slides'][0]['elements'][0]
    assert abs(ruban['layout']['height'] * 19.05 - 3) < 0.01                             # 540 pt = 19,05 cm
    # Undo / Redo : un pas par geste
    page.locator('.dm-workspace-canvas').click(position={'x': 5, 'y': 5})
    page.keyboard.press('Control+z'); save(page, pid)
    assert tableau(page, pid)['layout'] == zoome['layout']
    page.keyboard.press('Control+y'); save(page, pid)
    assert tableau(page, pid)['layout'] == ruban['layout']
    # F5 : même cadre
    box = noeud(page).bounding_box(); page.reload(); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='t0']")
    assert abs(noeud(page).bounding_box()['height'] - box['height']) < 1.5 and tableau(page, pid)['layout'] == ruban['layout']


def test_p8_10a_cadre_impossible_refuse_explicitement_sans_rien_modifier(app):
    lignes = [['Ligne %d avec un texte assez long pour revenir à la ligne' % i, i, 'x'] for i in range(12)]
    page, pid = app([{'rows': 12, 'cols': 3, 'values': lignes, 'layout': {'x': .1, 'y': .1, 'width': .5, 'height': .8, 'rotation': 0}}])
    avant = save(page, pid)['slides'][0]['elements'][0]
    entier(page)
    h = noeud(page).bounding_box()['height']
    pendant, apres = geste(page, 't0', 's', 0, -(h - 12))                               # quelques points de haut : impossible
    toast = page.locator('.dm-workspace-toast').last
    expect(toast).to_contain_text('Tableau trop petit pour son contenu'); expect(toast).to_contain_text('Hauteur minimale')
    assert abs(apres['height'] - h) < 1.5                                               # dernier état valide affiché
    assert save(page, pid)['slides'][0]['elements'][0] == avant                         # rien d'enregistré ni de modifié


# --- P8-10B : contenu adapté au cadre (marges, puis polices jusqu'à 2 pt), sans rien écrire ni perdre ------------------
VALEURS_B = [['Actions Monde', 1.5, None], ['Actions Etats-Unis', 2.25, None], ['Actions Europe', 3.5, None],
             ['Obligations', 4, None], ['Total', None, None]]
STYLE_B = {'cellStyles': {'r1': {'c1': {'fontSizePt': 16}}, 'r3': {'c2': {'format': {'kind': 'percent', 'decimals': 1, 'currency': None}}}}}
POLICES = """() => [...document.querySelectorAll(".dm-workspace-slide [data-dm-element-id='t0'] td")].map(td => parseFloat(getComputedStyle(td).fontSize))"""
TIENT = """() => { const n = document.querySelector(".dm-workspace-slide [data-dm-element-id='t0']"), t = n.querySelector('table');
  return t.getBoundingClientRect().height <= n.getBoundingClientRect().height + 1.5; }"""


def test_p8_10b_polices_reduites_proportionnelles_sans_derive_reversibles_donnees_intactes(app):
    page, pid = app([{'rows': 5, 'cols': 3, 'values': VALEURS_B, 'link': True, 'style': STYLE_B,
                      'merges': [{'rowKey': 'r4', 'columnKey': 'c2', 'rowSpan': 2, 'colSpan': 1}],
                      'layout': {'x': .1, 'y': .1, 'width': .6, 'height': .5, 'rotation': 0}}])
    cell(page, 2, 3).click(); page.get_by_role('textbox', name='Contenu de la cellule', exact=True).fill('=B2*2'); page.keyboard.press('Enter')
    ref = save(page, pid)['slides'][0]['elements'][0]
    assert ref['content']['rows'][1]['cells']['c3']['formula']['expr'] == '=B2*2'
    entier(page)
    initiales = page.evaluate(POLICES)
    echelle = page.evaluate("() => document.querySelector('.dm-workspace-slide').getBoundingClientRect().width / 960")
    h0 = noeud(page).bounding_box()['height']
    # 1. réduction franche (le contenu ne tient qu'avec des polices réduites)
    pendant, apres = geste(page, 't0', 's', 0, 45 * echelle - h0)
    assert abs(apres['height'] - pendant['height']) < 1.5 and page.evaluate(TIENT)
    reduites = page.evaluate(POLICES)
    assert reduites[0] < initiales[0] and min(reduites) >= 2 * echelle - 0.05      # 2 pt au moins
    assert abs(reduites[0] / reduites[1] - initiales[0] / initiales[1]) < 0.08              # proportions 16 / 11 conservées
    assert 'Police réduite' in (noeud(page).locator('.dm-workspace-el__body').first.get_attribute('title') or '')
    e1 = save(page, pid)['slides'][0]['elements'][0]
    assert e1['style']['cellStyles'] == ref['style']['cellStyles'] and e1['style'].get('fontSizePt') == ref['style'].get('fontSizePt')
    assert e1['content'] == ref['content'] and e1['bindings'] == ref['bindings']          # valeurs, formule, fusion, liaison
    # 2. un geste qui passe par d'autres tailles revient au même résultat : aucune dérive cumulative
    entier(page)
    b = noeud(page).locator(".dm-workspace-handle[data-dir='s']").bounding_box(); x, y = b['x'] + b['width'] / 2, b['y'] + b['height'] / 2
    page.mouse.move(x, y); page.mouse.down()
    for dy in (-15, 40, -10, 25, 0):
        page.mouse.move(x, y + dy, steps=3)
    page.mouse.up(); page.wait_for_timeout(150)
    assert page.evaluate(POLICES) == reduites and save(page, pid)['slides'][0]['elements'][0]['layout'] == e1['layout']
    # 3. agrandissement : les tailles d'origine reviennent exactement (rien d'irréversible)
    entier(page); geste(page, 't0', 's', 0, h0 - noeud(page).bounding_box()['height'])
    assert page.evaluate(POLICES) == initiales
    assert save(page, pid)['slides'][0]['elements'][0]['style']['cellStyles'] == ref['style']['cellStyles']
    # 4. Undo / Redo
    page.keyboard.press('Control+z'); expect(noeud(page)).to_have_attribute('data-dm-element-id', 't0')
    assert page.evaluate(POLICES) == reduites
    page.keyboard.press('Control+y'); assert page.evaluate(POLICES) == initiales
    # 5. limite physique : même à 2 pt et marges nulles, refus explicite, rien de modifié
    entier(page); avant = save(page, pid)['slides'][0]['elements'][0]
    entier(page); geste(page, 't0', 's', 0, 8 * echelle - noeud(page).bounding_box()['height'])
    expect(page.locator('.dm-workspace-toast').last).to_contain_text('Tableau trop petit')
    assert save(page, pid)['slides'][0]['elements'][0] == avant
    # 6. F5 : réduction rejouée à l'identique
    entier(page); geste(page, 't0', 's', 0, 45 * echelle - noeud(page).bounding_box()['height'])
    vues = page.evaluate(POLICES); save(page, pid); page.reload(); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='t0'] td")
    assert page.evaluate(POLICES) == vues


def test_p8_10c_polices_2_pt_menu_saisie_tableau_zone_de_texte_historique_f5(app):
    page, pid = app([{'rows': 2, 'cols': 2, 'values': [['a', 1], ['b', 2]], 'layout': {'x': .05, 'y': .05, 'width': .4, 'height': .2, 'rotation': 0}}])
    menu = page.locator(".dm-workspace-ribbon select[aria-label='Taille (pt)']")
    saisie = page.get_by_role('textbox', name='Taille de police (saisie)')
    # PATCH 1 (Phase 10) : la barre fx n'apparaît qu'avec une cellule active et rend sinon sa hauteur au canevas ; à zoom
    # « Ajuster » l'échelle de la slide change donc selon la sélection : elle est mesurée au moment de chaque contrôle.
    echelle_ = lambda: page.evaluate("() => document.querySelector('.dm-workspace-slide').getBoundingClientRect().width / 960")
    police = lambda r, c: float(cell(page, r, c).evaluate("td => parseFloat(getComputedStyle(td).fontSize)"))
    style = lambda r, c: ((tableau(page, pid)['style'].get('cellStyles') or {}).get('r%d' % r) or {}).get('c%d' % c, {}).get('fontSizePt')
    page.get_by_role('tab', name='Accueil', exact=True).click()
    cell(page, 1, 1).click()
    expect(page.locator('.dm-fx')).to_be_visible(); expect(page.locator('.dm-fx[data-dm-fx-attente]')).to_have_count(0)   # disposition stabilisée
    assert menu.locator('option').all_text_contents()[:7] == ['2', '3', '4', '5', '6', '7', '8']   # tailles sous 8 pt
    menu.select_option('2'); save(page, pid); assert style(1, 1) == 2                            # menu : 2 pt
    assert abs(police(1, 1) - 2 * echelle_()) < 0.05
    # saisie manuelle : la valeur actuelle est sélectionnée, Entrée applique, la cellule garde la sélection
    cell(page, 1, 2).click(); saisie.click()
    assert saisie.evaluate("i => i.selectionStart === 0 && i.selectionEnd === i.value.length && i.value.length > 0")
    page.keyboard.type('3'); page.keyboard.press('Enter')
    expect(saisie).to_have_value('3'); expect(saisie).not_to_be_focused()
    assert abs(police(1, 2) - 3 * echelle_()) < 0.05 and page.locator('.dm-workspace-slide .dm-workspace-cell--active').count() == 1
    # pendant la frappe rien n'est appliqué ; Échap annule
    saisie.click(); page.keyboard.type('9'); assert abs(police(1, 2) - 3 * echelle_()) < 0.05
    page.keyboard.press('Escape'); expect(saisie).to_have_value('3')
    # valeurs invalides : message explicite, rien d'appliqué
    for texte, message in (('0', 'Taille attendue de 1 à 4000 pt'), ('abc', 'taille attendue en points'), ('2,55', 'une décimale au plus'), ('4001', 'Taille attendue de 1 à 4000 pt')):
        saisie.click(); page.keyboard.type(texte); page.keyboard.press('Enter')
        expect(page.locator('.dm-workspace-toast').last).to_contain_text(message)
        page.keyboard.press('Escape')
    save(page, pid); assert style(1, 2) == 3
    cell(page, 1, 2).click(); saisie.click(); page.keyboard.type('5,5'); page.keyboard.press('Enter')   # décimale
    save(page, pid); assert style(1, 2) == 5.5
    # zone de texte : même champ
    page.get_by_role('tab', name='Insertion').click()
    page.locator('.dm-workspace-ribbon').get_by_role('button', name='Zone de texte', exact=True).click()
    page.keyboard.press('Escape')
    zone = next(e for e in save(page, pid)['slides'][0]['elements'] if e['kind'] == 'text')
    noeud(page, zone['elementId']).click()
    page.get_by_role('tab', name='Accueil', exact=True).click()
    saisie.click(); page.keyboard.type('5'); page.keyboard.press('Enter')
    apres = next(e for e in save(page, pid)['slides'][0]['elements'] if e['elementId'] == zone['elementId'])
    assert '"fontSizePt": 5' in __import__('json').dumps(apres) and apres['content'] == {**apres['content']}
    # Undo / Redo (une opération), F5
    page.keyboard.press('Control+z'); avant = next(e for e in save(page, pid)['slides'][0]['elements'] if e['elementId'] == zone['elementId'])
    assert '"fontSizePt": 5' not in __import__('json').dumps(avant)
    page.keyboard.press('Control+y'); assert next(e for e in save(page, pid)['slides'][0]['elements'] if e['elementId'] == zone['elementId']) == apres
    page.reload(); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='t0'] td")
    cell(page, 1, 2).click(); page.get_by_role('tab', name='Accueil', exact=True).click()
    expect(saisie).to_have_value('5.5'); assert style(1, 1) == 2 and style(1, 2) == 5.5


def test_p8_10b_largeur_marges_horizontales_puis_polices(app):
    longues = [['Indice actions internationales grande capitalisation', 'Libellé long de la seconde colonne'] for _ in range(3)]
    page, pid = app([{'rows': 3, 'cols': 2, 'values': longues, 'layout': {'x': .1, 'y': .1, 'width': .7, 'height': .1, 'rotation': 0}}])
    ref = save(page, pid)['slides'][0]['elements'][0]
    entier(page)
    marges0 = page.evaluate("() => parseFloat(getComputedStyle(document.querySelector(\".dm-workspace-slide [data-dm-element-id='t0'] td\")).paddingLeft)")
    w0 = noeud(page).bounding_box()['width']
    pendant, apres = geste(page, 't0', 'e', -(w0 * 0.55), 0)
    assert abs(apres['width'] - pendant['width']) < 1.5 and page.evaluate(TIENT)
    marges1 = page.evaluate("() => parseFloat(getComputedStyle(document.querySelector(\".dm-workspace-slide [data-dm-element-id='t0'] td\")).paddingLeft)")
    assert marges1 < marges0                                                           # marges gauche/droite réduites d'abord
    e = save(page, pid)['slides'][0]['elements'][0]
    assert e['content'] == ref['content'] and e['style'] == ref['style'] and e['layout']['width'] < ref['layout']['width']
