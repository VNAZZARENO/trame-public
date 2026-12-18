"""Mode Calcul du Workspace (barre fx) : coordonnées A1, sélections Excel, références insérées par clic au curseur,
validation et annulation, dépendances, Undo/Redo, sauvegarde et F5. Vrai Workspace et vrai moteur de formules
(capacité trame-calc-1 activée), serveur FastAPI réel, données exclusivement synthétiques, DataLoader factice.
Numérotation du moteur : première ligne du tableau = 1 (les anciens en-têtes sont des lignes normales depuis la Phase 5)."""
import os
import threading

import pytest
from playwright.sync_api import expect

from conftest import ServeurLocal
from test_phase5_sidebar_donnees import _FauxDataLoader
from test_panneau_donnees import _lancer_trame
from test_p5_batch3_clipboard import app, save  # noqa: F401
from test_p6_batch02_fx import cell, fx
from test_p6_batch03_return_trial import project


@pytest.fixture(scope='module')
def trame(tmp_path_factory):
    faux = ServeurLocal(('127.0.0.1', 0), _FauxDataLoader)
    threading.Thread(target=faux.serve_forever, daemon=True).start()
    old = os.environ.get('TRAME_PHASE6_CALCULATIONS'); os.environ['TRAME_PHASE6_CALCULATIONS'] = '1'
    try:
        server, url = _lancer_trame(tmp_path_factory.mktemp('calc-mode'), f'http://127.0.0.1:{faux.server_address[1]}/api')
    finally:
        if old is None: os.environ.pop('TRAME_PHASE6_CALCULATIONS', None)
        else: os.environ['TRAME_PHASE6_CALCULATIONS'] = old
    yield url
    server.should_exit = True; faux.shutdown()


VALEURS = [[10, 5, None, None, 7], [20, 4, None, None, 5], [30, None, None, None, 2]]   # A1..E3 ; B3 vide (fusion A3:B3)


def ouvrir(app, **extra):
    page, pid = app([dict({'rows': 3, 'cols': 5, 'values': VALEURS, 'layout': {'x': .1, 'y': .2, 'width': .7, 'height': .4, 'rotation': 0}}, **extra)])
    cell(page, 1, 1).click()
    expect(page.locator('.dm-fx__address')).to_have_text('A1')
    return page, pid


def calc(page, on=True):
    b = page.locator('[data-ref=btnCalc]')
    if (b.get_attribute('aria-checked') == 'true') != on: b.click()
    expect(b).to_have_attribute('aria-checked', 'true' if on else 'false')


def selected(page):
    return page.locator('.dm-workspace-slide .dm-workspace-cell--selected').count()


def address(page):
    return page.locator('.dm-fx__address').text_content()


def test_mode_calcul_coordonnees_sans_ecriture(app):
    page, pid = ouvrir(app)
    avant = save(page, pid); cell(page, 1, 1).click()
    # PATCH 1 (Phase 10) : la barre fx apparaît une fois le geste du pointeur terminé (fenêtre du double-clic) et décale le
    # canevas ; on mesure les en-têtes du mode Calcul sur la disposition stabilisée.
    expect(page.locator('.dm-fx')).to_be_visible(); expect(page.locator('.dm-fx[data-dm-fx-attente]')).to_have_count(0)
    detect =page.locator('[data-ref=btnDetect]').get_attribute('aria-checked')
    calc(page, True)
    cols, rows = page.locator('.dm-calc-head--col'), page.locator('.dm-calc-head--row')
    assert cols.all_text_contents() == ['A', 'B', 'C', 'D', 'E'] and rows.all_text_contents() == ['1', '2', '3']
    assert page.locator('.dm-workspace-slide .dm-calc-head').count() == 0           # calque hors de la slide
    assert page.locator('[data-ref=btnDetect]').get_attribute('aria-checked') == detect   # indépendant du Repérage

    def aligne():   # chaque lettre au-dessus de sa colonne, chaque numéro à gauche de sa ligne
        for c in range(5):
            h, td = cols.nth(c).bounding_box(), cell(page, 1, c + 1).bounding_box()
            assert abs((h['x'] + h['width'] / 2) - (td['x'] + td['width'] / 2)) < 3 and h['y'] + h['height'] <= td['y']
        h, td = rows.nth(1).bounding_box(), cell(page, 2, 1).bounding_box()
        assert abs((h['y'] + h['height'] / 2) - (td['y'] + td['height'] / 2)) < 3 and h['x'] + h['width'] <= td['x']
    aligne()
    page.locator('select:has(option[value="fit"])').select_option('2'); aligne()    # zoom 200 %
    page.locator('.dm-workspace-canvas').evaluate('c => c.scrollBy(120, 80)'); page.wait_for_timeout(100); aligne()
    page.set_viewport_size({'width': 1300, 'height': 900}); page.wait_for_timeout(300); aligne()
    page.locator('select:has(option[value="fit"])').select_option('fit')
    calc(page, False)
    assert page.locator('.dm-calc-head').count() == 0
    expect(page.locator('[data-ref=btnUndo]')).to_be_disabled()                     # aucune écriture, aucun historique
    assert page.locator('.dm-workspace-savestate--dirty').count() == 0
    apres = project(page, pid)
    assert apres['slides'] == avant['slides'] and 'dm-calc' not in str(apres) and 'dm-fx' not in str(apres)


def test_selections_excel(app):
    page, pid = ouvrir(app); calc(page, True)
    cell(page, 1, 2).click(); assert selected(page) == 1 and address(page) == 'B1'
    cell(page, 3, 4).click(modifiers=['Control']); assert selected(page) == 2              # Ctrl + clic : ajout
    cell(page, 3, 4).click(modifiers=['Control']); assert selected(page) == 1              # Ctrl + clic : retrait
    cell(page, 2, 3).click(modifiers=['Shift']); assert selected(page) == 4                # Maj : B1:C2 depuis l'ancre
    cell(page, 1, 5).click(modifiers=['Control', 'Shift']); assert selected(page) == 6     # + rectangle B1:E1 (D1, E1 nouvelles)
    page.locator('.dm-calc-head--col').nth(3).click(); assert selected(page) == 3          # colonne D
    page.locator('.dm-calc-head--row').nth(1).click(modifiers=['Control']); assert selected(page) == 3 + 5 - 1   # + ligne 2
    assert page.locator('.dm-calc-head--on').count() >= 2
    a, b = cell(page, 1, 1).bounding_box(), cell(page, 2, 2).bounding_box()            # glisser : A1:B2
    page.mouse.move(a['x'] + 5, a['y'] + 5); page.mouse.down(); page.mouse.move(b['x'] + 5, b['y'] + 5, steps=4); page.mouse.up()
    assert selected(page) == 4 and address(page) == 'A1'
    cell(page, 2, 2).click(); page.keyboard.press('ArrowRight'); assert address(page) == 'C2'
    page.keyboard.press('Shift+ArrowDown'); assert selected(page) == 2 and address(page) == 'C2'
    page.locator('.dm-workspace-canvas').click(position={'x': 5, 'y': 5})                 # hors tableau : repères retirés
    assert page.locator('.dm-calc-head').count() == 0
    assert project(page, pid)['slides'][0]['elements'][0]['content']['rows'][0]['cells']['c1']['value'] == 10   # rien d'écrit


def test_formule_par_clics_cible_fixe_dependances_undo_f5(app):
    page, pid = ouvrir(app); calc(page, True)
    cell(page, 1, 4).click(); page.keyboard.press('=')                                   # P8 (décision finale) : « = » édite DANS la cellule
    expect(page.locator('.dm-workspace-slide [contenteditable]')).to_have_count(1); expect(fx(page)).to_have_value('=')
    cell(page, 1, 5).click(); expect(fx(page)).to_have_value('=E1')                        # clic : référence insérée
    page.keyboard.type('+'); cell(page, 2, 5).click(); expect(fx(page)).to_have_value('=E1+E2')
    assert address(page) == 'D1'                                                         # la cible n'a pas bougé
    assert page.locator('.dm-workspace-slide .dm-fx-ref').count() == 2 and page.locator('.dm-workspace-slide .dm-fx-target').count() == 1
    page.keyboard.press('Enter')
    expect(cell(page, 1, 4)).to_have_text('12'); assert address(page) == 'D1'           # P8-08 : Entrée valide et garde la cellule
    assert page.locator('.dm-workspace-slide .dm-fx-ref').count() == 0
    cell(page, 2, 4).click()
    fx(page).click(); fx(page).fill('=E1+E2'); page.keyboard.press('Enter')                # même formule au clavier (D2)
    s = save(page, pid); rows = s['slides'][0]['elements'][0]['content']['rows']
    d1, d2 = rows[0]['cells']['c4'], rows[1]['cells']['c4']
    assert d1['formula']['expr'] == d2['formula']['expr'] == '=E1+E2' and d1['value'] == d2['value'] == 12
    assert {k: v for k, v in d1['formula'].items() if k != 'signature'} == {k: v for k, v in d2['formula'].items() if k != 'signature'}
    cell(page, 1, 5).click(); fx(page).fill('10'); page.keyboard.press('Enter')          # source modifiée : recalcul
    expect(cell(page, 1, 4)).to_have_text('15')
    page.keyboard.press('Escape'); page.locator('.dm-workspace-canvas').click(position={'x': 5, 'y': 5})
    page.keyboard.press('Control+z'); expect(cell(page, 1, 4)).to_have_text('12')
    page.keyboard.press('Control+y'); expect(cell(page, 1, 4)).to_have_text('15')
    saved = save(page, pid); page.reload(); page.wait_for_selector('.dm-workspace-slide [data-dm-element-id="t0"]')
    expect(cell(page, 1, 4)).to_have_text('15'); cell(page, 1, 4).click(); expect(fx(page)).to_have_value('=E1+E2')
    assert project(page, pid)['slides'] == saved['slides'] and 'dm-fx' not in str(saved)


def test_curseur_remplacement_annulation_et_erreurs(app):
    page, pid = ouvrir(app); calc(page, True)
    cell(page, 1, 3).click(); fx(page).click(); page.keyboard.type('=A1+B1')             # barre fx éditée volontairement (clic)
    fx(page).evaluate('t => t.setSelectionRange(4, 6)')                                  # « B1 » sélectionné
    cell(page, 2, 3).click(); expect(fx(page)).to_have_value('=A1+C2')                     # remplacé exactement
    fx(page).evaluate('t => t.setSelectionRange(3, 3)'); page.keyboard.type('*2')
    expect(fx(page)).to_have_value('=A1*2+C2')
    fx(page).evaluate('t => t.setSelectionRange(1, 1)'); cell(page, 3, 1).click()         # insertion au début : aucun opérateur ajouté
    expect(fx(page)).to_have_value('=A3A1*2+C2'); assert fx(page).evaluate('t => t.selectionStart') == 3
    page.keyboard.press('Enter')                                                         # syntaxe invalide : rien d'écrit
    expect(page.locator('.dm-fx__message')).to_contain_text('Formule invalide')
    expect(fx(page)).to_have_value('=A3A1*2+C2'); assert address(page) == 'C1'
    assert project(page, pid)['slides'][0]['elements'][0]['content']['rows'][0]['cells']['c3']['value'] is None
    page.keyboard.press('Escape'); expect(fx(page)).to_have_value('')                    # Échap : état précédent restauré
    assert page.locator('.dm-workspace-slide .dm-fx-ref').count() == 0
    # glisser pendant la saisie : plage insérée ; Tab valide et avance
    cell(page, 1, 3).click(); page.keyboard.press('='); page.keyboard.type('SOMME(')
    a, b = cell(page, 1, 1).bounding_box(), cell(page, 3, 2).bounding_box()
    page.mouse.move(a['x'] + 5, a['y'] + 5); page.mouse.down(); page.mouse.move(b['x'] + 5, b['y'] + 5, steps=5); page.mouse.up()
    expect(fx(page)).to_have_value('=SOMME(A1:B3'); page.keyboard.type(')'); page.keyboard.press('Tab')
    expect(cell(page, 1, 3)).to_have_text('69'); assert address(page) == 'D1'           # 10+20+30+5+4 (B3 vide ignorée)
    # F2 : formule existante chargée, curseur en fin ; Échap restaure (barre compacte : plus de bouton Annuler visible)
    cell(page, 1, 3).click(); page.keyboard.press('F2')                                  # P8 (décision finale) : F2 édite DANS la cellule
    expect(page.locator('.dm-workspace-slide [contenteditable]')).to_have_count(1)
    expect(fx(page)).to_have_value('=SOMME(A1:B3)')
    assert page.evaluate("() => { const s = getSelection(), n = document.querySelector('.dm-workspace-slide [contenteditable]');"
                         " const r = document.createRange(); r.selectNodeContents(n); r.setEnd(s.focusNode, s.focusOffset);"
                         " return s.isCollapsed && r.toString().length === n.textContent.length; }")    # curseur en fin
    page.keyboard.type('+1'); page.keyboard.press('Escape'); expect(fx(page)).to_have_value('=SOMME(A1:B3)')
    expect(cell(page, 1, 3)).to_have_text('69')
    # opérations, priorités, décimales, erreurs, cycles (direct et indirect)
    cas = [('=A1+B1', '15'), ('=A1-B1', '5'), ('=A1*B1', '50'), ('=A1/B1', '2'), ('=1+2*3', '7'), ('=(1+2)*3', '9'),
           ('=1,5*2', '3'), ('=A1/0', '#DIV/0!'), ('=Z99', '#REF!'), ('=C1', '#CYCLE!')]
    for formule, attendu in cas:
        cell(page, 1, 3).click(); fx(page).fill(formule); page.keyboard.press('Enter')
        expect(cell(page, 1, 3)).to_have_text(attendu)
    cell(page, 1, 3).click(); fx(page).fill('=D1'); page.keyboard.press('Enter')
    cell(page, 1, 4).click(); fx(page).fill('=C1'); page.keyboard.press('Enter')
    expect(cell(page, 1, 3)).to_have_text('#CYCLE!'); expect(cell(page, 1, 4)).to_have_text('#CYCLE!')
    # dépendance indirecte : A2 = 20 → B2 = A2*2 → C2 = B2+5
    cell(page, 2, 2).click(); fx(page).fill('=A2*2'); page.keyboard.press('Enter')
    cell(page, 2, 3).click(); fx(page).fill('=B2+5'); page.keyboard.press('Enter')
    expect(cell(page, 2, 3)).to_have_text('45')
    cell(page, 2, 1).click(); fx(page).fill('15'); page.keyboard.press('Enter')
    expect(cell(page, 2, 2)).to_have_text('30'); expect(cell(page, 2, 3)).to_have_text('35')


def test_compatibilite_liaison_fusion_et_mode_off(app):
    page, pid = ouvrir(app, link=True, merges=[{'rowKey': 'r3', 'columnKey': 'c1', 'rowSpan': 1, 'colSpan': 2}])
    calc(page, True)
    assert page.locator('.dm-calc-head--col').all_text_contents() == ['A', 'B', 'C', 'D', 'E']   # fusion A3:B3 : colonnes intactes
    assert page.locator('.dm-calc-head--row').all_text_contents() == ['1', '2', '3']
    cell(page, 1, 3).click(); page.keyboard.press('='); cell(page, 3, 1).click()
    expect(fx(page)).to_have_value('=A3')                                                # cellule fusionnée : son adresse d'origine
    page.keyboard.press('Escape')
    cell(page, 1, 3).click(); page.keyboard.press('='); cell(page, 1, 2).click()           # B1 reliée au DataLoader (factice)
    expect(fx(page)).to_have_value('=B1'); page.keyboard.press('Enter')
    expect(cell(page, 1, 3)).to_contain_text('108')
    # mode OFF : le clic sélectionne (aucune insertion de référence) ; formules et liaisons conservées
    calc(page, False)
    cell(page, 2, 3).click(); fx(page).click(); fx(page).fill('=A1'); cell(page, 1, 1).click()
    assert address(page) == 'A1' and page.locator('.dm-calc-head').count() == 0
    s = save(page, pid); t = s['slides'][0]['elements'][0]; rows = t['content']['rows']
    assert rows[0]['cells']['c3']['formula']['expr'] == '=B1' and rows[1]['cells']['c3']['value'] is None
    assert rows[0]['cells']['c2']['bindingId'] == 'financial-0' and t['bindings'][0]['seriesId'] == 'fixture_fonds|ZZF01 XX|NAV'
