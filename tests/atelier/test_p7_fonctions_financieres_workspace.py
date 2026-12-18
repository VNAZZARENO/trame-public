"""P6-10 dans le vrai Workspace : RENDEMENT_LOG et VARIATION saisies par la barre fx (mode Calcul), références et
plages refusées, recalcul des dépendances, erreur puis correction, Undo/Redo, sauvegarde et F5, fusion, cellule
DataLoader (factice) intacte, changement de slide, mode Calcul OFF. Valeurs attendues calculées en Python (math)."""
import math

from playwright.sync_api import expect

from test_calc_mode import trame, calc, ouvrir  # noqa: F401
from test_p5_batch3_clipboard import app, save  # noqa: F401
from test_p6_batch02_fx import cell, fx
from test_p6_batch03_return_trial import project


def saisir(page, r, c, texte):
    cell(page, r, c).click(); fx(page).fill(texte); page.keyboard.press('Enter')


def valeur(page, pid, r, c, t=0, slide=0):
    return project(page, pid)['slides'][slide]['elements'][t]['content']['rows'][r - 1]['cells']['c%d' % c]


def test_fonctions_par_la_barre_dependances_erreur_undo_f5(app):
    page, pid = ouvrir(app); calc(page, True)                       # A1=10 A2=20 A3=30 ; B1=5 B2=4
    cell(page, 1, 3).click(); page.keyboard.press('=')              # par clics : =RENDEMENT_LOG(A2;A1)
    page.keyboard.type('RENDEMENT_LOG('); cell(page, 2, 1).click(); page.keyboard.type(';'); cell(page, 1, 1).click()
    page.keyboard.type(')'); expect(fx(page)).to_have_value('=RENDEMENT_LOG(A2;A1)'); page.keyboard.press('Enter')
    saisir(page, 1, 4, '=VARIATION(A2;A1)')
    saisir(page, 2, 4, '=ARRONDI(RENDEMENT_LOG(A3;A1)*100;2)+VARIATION(A3;A2)')
    saisir(page, 3, 4, '=C1*100+D1')                                 # dépendance de second niveau
    save(page, pid)
    assert abs(valeur(page, pid, 1, 3)['value'] - math.log(2)) < 1e-15
    assert valeur(page, pid, 1, 4)['value'] == 10
    assert abs(valeur(page, pid, 2, 4)['value'] - (round(math.log(3) * 100, 2) + 10)) < 1e-12        # 109,86 + 10
    assert abs(valeur(page, pid, 3, 4)['value'] - (math.log(2) * 100 + 10)) < 1e-12
    expect(cell(page, 1, 4)).to_have_text('10')
    saisir(page, 1, 1, '15')                                          # source modifiée : recalcul en chaîne
    expect(cell(page, 1, 4)).to_have_text('5'); save(page, pid)
    assert abs(valeur(page, pid, 1, 3)['value'] - math.log(20 / 15)) < 1e-15
    assert abs(valeur(page, pid, 3, 4)['value'] - (math.log(20 / 15) * 100 + 5)) < 1e-12
    saisir(page, 1, 1, '0')                                           # domaine : erreur explicite, jamais un nombre inventé
    expect(cell(page, 1, 3)).to_have_text('#NOMBRE!'); expect(cell(page, 3, 4)).to_have_text('#NOMBRE!')
    expect(cell(page, 1, 4)).to_have_text('20')                       # VARIATION reste définie (aucune division)
    save(page, pid); assert valeur(page, pid, 1, 3)['value'] is None and valeur(page, pid, 1, 3)['formula']['error'] == '#NOMBRE!'
    saisir(page, 1, 1, '10')                                          # correction
    expect(cell(page, 1, 4)).to_have_text('10'); save(page, pid)
    assert abs(valeur(page, pid, 1, 3)['value'] - math.log(2)) < 1e-15
    page.keyboard.press('Escape'); page.locator('.dm-workspace-canvas').click(position={'x': 5, 'y': 5})
    page.keyboard.press('Control+z'); expect(cell(page, 1, 3)).to_have_text('#NOMBRE!')
    page.keyboard.press('Control+y'); expect(cell(page, 1, 4)).to_have_text('10')
    saved = save(page, pid); page.reload(); page.wait_for_selector('.dm-workspace-slide [data-dm-element-id="t0"]')
    cell(page, 2, 4).click(); expect(fx(page)).to_have_value('=ARRONDI(RENDEMENT_LOG(A3;A1)*100;2)+VARIATION(A3;A2)')
    assert project(page, pid)['slides'] == saved['slides']
    # erreurs de saisie : plage refusée, nom non arbitré refusé, texte jamais converti
    saisir(page, 3, 3, '=RENDEMENT_LOG(A1:A2;1)'); expect(cell(page, 3, 3)).to_have_text('#VALEUR!')
    saisir(page, 3, 3, '=SHARPE.X(A1:A3;0;12)'); expect(cell(page, 3, 3)).to_have_text('#NOM?')
    saisir(page, 3, 3, '=VARIATION(A1;C2)'); expect(cell(page, 3, 3)).to_have_text('#DONNEE!')      # C2 vide


def test_fusion_liaison_slide_et_mode_off(app):
    page, pid = app([{'rows': 3, 'cols': 5, 'values': [[10, 5, None, None, 7], [20, 4, None, None, 5], [30, None, None, None, 2]],
                      'layout': {'x': .1, 'y': .2, 'width': .7, 'height': .4, 'rotation': 0}, 'link': True,
                      'merges': [{'rowKey': 'r3', 'columnKey': 'c1', 'rowSpan': 1, 'colSpan': 2}]},
                     {'rows': 2, 'cols': 2, 'values': [[1, 2], [3, 4]], 'slide': 1}])
    cell(page, 1, 1).click(); calc(page, True)
    saisir(page, 1, 3, '=VARIATION(A3;A1)'); expect(cell(page, 1, 3)).to_have_text('20')          # A3 fusionnée (origine)
    saisir(page, 2, 3, '=RENDEMENT_LOG(B1;A1)')                       # B1 reliée au DataLoader factice (108,31)
    save(page, pid)
    assert abs(valeur(page, pid, 2, 3)['value'] - math.log(108.31 / 10)) < 1e-15
    b1 = valeur(page, pid, 1, 2); assert b1['value'] == 108.31 and b1['bindingId'] == 'financial-0' and 'formula' not in b1
    page.locator('.dm-workspace-thumb').nth(1).click(); page.wait_for_timeout(200)              # changement de slide
    page.locator('.dm-workspace-thumb').nth(0).click(); expect(cell(page, 1, 3)).to_have_text('20')
    calc(page, False)                                                 # mode OFF : formules conservées et éditables
    saisir(page, 3, 4, '=VARIATION(E1;E3)'); expect(cell(page, 3, 4)).to_have_text('5')
    assert page.locator('.dm-calc-head, .dm-calc-cell').count() == 0
    s = save(page, pid); rows = s['slides'][0]['elements'][0]['content']['rows']
    assert rows[0]['cells']['c3']['formula']['expr'] == '=VARIATION(A3;A1)' and rows[2]['cells']['c4']['formula']['expr'] == '=VARIATION(E1;E3)'
    assert 'dm-calc' not in str(s)
