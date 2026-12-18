"""P6-11 dans le vrai Workspace (serveur FastAPI temporaire, capacité trame-calc-1 activée sur CE serveur seulement,
DataLoader factice, données synthétiques) : tableau vierge, saisie numérique et texte par la barre fx, MEDIANE,
ECARTYPE.STANDARD, RACINE/PUISSANCE/LN/EXP, NB.SI/SOMME.SI, RECHERCHEX/INDEX/EQUIV, cascade, erreur puis correction,
Undo/Redo, sauvegarde et F5, mode Calcul ON/OFF, cellule fusionnée, liaison DataLoader, fonctions du batch 01.
Valeurs attendues calculées en Python (statistics, math, Fraction), jamais par le moteur TRAME."""
import math
import os
import statistics
from fractions import Fraction

from playwright.sync_api import expect

from test_calc_mode import trame, calc  # noqa: F401
from test_p5_batch3_clipboard import app, save  # noqa: F401
from test_p6_batch02_fx import cell, fx
from test_p6_batch03_return_trial import project


def saisir(page, r, c, texte):
    cell(page, r, c).click(); fx(page).fill(texte); page.keyboard.press('Enter')


def cellule(projet, r, c, slide=0):
    return projet['slides'][slide]['elements'][0]['content']['rows'][r - 1]['cells']['c%d' % c]


VIERGE = [[None] * 6 for _ in range(6)]
LAYOUT = {'x': .05, 'y': .12, 'width': .9, 'height': .5, 'rotation': 0}


def test_tableau_vierge_fonctions_classiques_cascade_erreurs_undo_f5(app):
    page, pid = app([{'rows': 6, 'cols': 6, 'values': VIERGE, 'layout': LAYOUT}])
    cell(page, 1, 1).click(); calc(page, True)
    a = [1, 3, 9, 4, 2]; b = ['FUND_A', 'ABC', 'XYZ', 'FUND_A', 'DEF']; c = [10, 20, 30, 40, 50]
    for i in range(5):                                              # saisie numérique et texte dans un tableau vierge
        saisir(page, i + 1, 1, str(a[i])); saisir(page, i + 1, 2, b[i]); saisir(page, i + 1, 3, str(c[i]))
    saisir(page, 1, 4, '=MEDIANE(A1:A5)')
    saisir(page, 2, 4, '=ECARTYPE.STANDARD(A1:A5)')
    saisir(page, 3, 4, '=PUISSANCE(RACINE(A3);2)+LN(1)+EXP(0)')
    saisir(page, 4, 4, '=NB.SI(B1:B5;"FUND_A")')
    saisir(page, 5, 4, '=SOMME.SI(B1:B5;"FUND_A";C1:C5)')
    saisir(page, 1, 5, '=RECHERCHEX("XYZ";B1:B5;C1:C5)')
    saisir(page, 2, 5, '=INDEX(A1:C5;EQUIV("DEF";B1:B5;0);3)')
    saisir(page, 3, 5, '=D1*2+D4')                                  # dépendance de second niveau
    saisir(page, 4, 5, '=RECHERCHEX("ZZZ";B1:B5;C1:C5;-1)')
    saisir(page, 5, 5, '=NB.SI(A1:A5;">2")')
    p = save(page, pid)
    v = lambda r, k: cellule(p, r, k)['value']
    assert cellule(p, 1, 1) == {'value': 1, 'bindingId': None} and cellule(p, 1, 2)['value'] == 'FUND_A'   # saisie typée
    assert v(1, 4) == float(statistics.median(a)) == 3
    assert abs(v(2, 4) - math.sqrt(float(statistics.variance([Fraction(x) for x in a])))) < 1e-15   # n−1, Fraction exacte
    assert v(3, 4) == 10 and v(4, 4) == 2 and v(5, 4) == 50
    assert v(1, 5) == 30 and v(2, 5) == 50 and v(3, 5) == 8 and v(4, 5) == -1 and v(5, 5) == sum(1 for x in a if x > 2) == 3
    assert cellule(p, 1, 4)['formula']['expr'] == '=MEDIANE(A1:A5)' and cellule(p, 1, 4)['formula']['state'] == 'valid'
    expect(cell(page, 1, 5)).to_have_text('30'); expect(cell(page, 4, 4)).to_have_text('2')
    # source modifiée : recalcul des dépendances en cascade
    saisir(page, 1, 1, '10')                                         # A = 10,3,9,4,2 → médiane 4
    expect(cell(page, 1, 4)).to_have_text('4'); expect(cell(page, 3, 5)).to_have_text('10')
    p = save(page, pid)
    assert abs(cellule(p, 2, 4)['value'] - math.sqrt(float(statistics.variance([Fraction(x) for x in [10, 3, 9, 4, 2]])))) < 1e-14
    assert cellule(p, 5, 5)['value'] == sum(1 for x in [10, 3, 9, 4, 2] if x > 2) == 4
    # erreurs explicites puis correction
    saisir(page, 3, 2, 'XYW'); expect(cell(page, 1, 5)).to_have_text('#N/A')
    saisir(page, 3, 1, '-1'); expect(cell(page, 3, 4)).to_have_text('#NOMBRE!')
    p = save(page, pid)
    assert cellule(p, 1, 5)['value'] is None and cellule(p, 1, 5)['formula']['error'] == '#N/A'
    assert cellule(p, 3, 4)['formula']['error'] == '#NOMBRE!'
    saisir(page, 3, 1, '9'); expect(cell(page, 3, 4)).to_have_text('10')
    saisir(page, 3, 2, 'XYZ'); expect(cell(page, 1, 5)).to_have_text('30')
    # Undo / Redo
    page.keyboard.press('Escape'); page.locator('.dm-workspace-canvas').click(position={'x': 5, 'y': 5})
    page.keyboard.press('Control+z'); expect(cell(page, 1, 5)).to_have_text('#N/A')
    page.keyboard.press('Control+y'); expect(cell(page, 1, 5)).to_have_text('30')
    # sauvegarde puis F5 : formules, résultats bruts et références restaurés à l'identique
    saved = save(page, pid); page.reload(); page.wait_for_selector('.dm-workspace-slide [data-dm-element-id="t0"]')
    cell(page, 2, 5).click(); expect(fx(page)).to_have_value('=INDEX(A1:C5;EQUIV("DEF";B1:B5;0);3)')
    cell(page, 2, 4).click(); expect(fx(page)).to_have_value('=ECARTYPE.STANDARD(A1:A5)')
    assert project(page, pid)['slides'] == saved['slides']
    expect(cell(page, 1, 5)).to_have_text('30'); expect(cell(page, 2, 5)).to_have_text('50')
    if os.environ.get('TRAME_CAPTURES'):                            # preuve visuelle facultative, hors dépôt
        cell(page, 2, 5).click(); page.screenshot(path=os.path.join(os.environ['TRAME_CAPTURES'], 'p6-11_workspace_apres_f5.png'))
    # erreurs de saisie : types et formes refusés explicitement
    saisir(page, 6, 1, '=MEDIANE(B1:B5)'); expect(cell(page, 6, 1)).to_have_text('#DONNEE!')       # aucun nombre
    saisir(page, 6, 1, '=NB.SI(A1:A5;"P*")'); expect(cell(page, 6, 1)).to_have_text('0')           # 02B : joker, aucun texte en A
    saisir(page, 6, 1, '=NB.SI(A1:A5;"P~a")'); expect(cell(page, 6, 1)).to_have_text('#VALEUR!')   # ~ hors * ? ~ : refusé
    saisir(page, 6, 1, '=INDEX(A1:C5;0;1)'); expect(cell(page, 6, 1)).to_have_text('#REF!')
    saisir(page, 6, 1, '=EQUIV(3;A1:A5;1)'); expect(cell(page, 6, 1)).to_have_text('#VALEUR!')     # mode 0 seul
    saisir(page, 6, 1, '=ECARTYPE.STANDARD(A1)'); expect(cell(page, 6, 1)).to_have_text('#DIV/0!')
    saisir(page, 6, 1, '=RACINE(F6)'); expect(cell(page, 6, 1)).to_have_text('#DONNEE!')           # F6 vide
    saisir(page, 6, 1, '=EQUIV(4;A1:A5;0)'); expect(cell(page, 6, 1)).to_have_text('4')            # correction


def test_fusion_liaison_batch01_et_mode_off(app):
    page, pid = app([{'rows': 4, 'cols': 5, 'values': [[10, 5, None, None, None], [20, 4, None, None, None],
                                                        [30, None, None, None, None], [40, 7, None, None, None]],
                      'layout': LAYOUT, 'link': True,
                      'merges': [{'rowKey': 'r3', 'columnKey': 'c1', 'rowSpan': 1, 'colSpan': 2}]},
                     {'rows': 2, 'cols': 2, 'values': [[1, 2], [3, 4]], 'slide': 1}])
    cell(page, 1, 1).click(); calc(page, True)
    saisir(page, 1, 3, '=INDEX(A3:B3;1;1)'); expect(cell(page, 1, 3)).to_have_text('30')            # origine de la fusion
    saisir(page, 2, 3, '=INDEX(A3:B3;1;2)'); expect(cell(page, 2, 3)).to_have_text('#DONNEE!')      # cellule couverte : vide
    saisir(page, 3, 3, '=MEDIANE(B1:B4)')                            # B1 reliée au DataLoader factice (108,31) ; B3 couverte ignorée
    saisir(page, 4, 3, '=RENDEMENT_LOG(A2;A1)+VARIATION(A4;A1)')     # batch 01 inchangé
    saisir(page, 1, 4, '=SOMME.SI(A1:A4;">=20";B1:B4)')              # B3 couverte (vide) ignorée dans la somme
    p = save(page, pid)
    assert cellule(p, 3, 3)['value'] == float(statistics.median([108.31, 4, 7])) == 7
    assert abs(cellule(p, 4, 3)['value'] - (math.log(2) + 30)) < 1e-14
    assert cellule(p, 1, 4)['value'] == 4 + 7
    b1 = cellule(p, 1, 2); assert b1['value'] == 108.31 and b1['bindingId'] == 'financial-0' and 'formula' not in b1
    page.locator('.dm-workspace-thumb').nth(1).click(); page.wait_for_timeout(200)                 # changement de slide
    page.locator('.dm-workspace-thumb').nth(0).click(); expect(cell(page, 1, 3)).to_have_text('30')
    calc(page, False)                                                # mode OFF : formules conservées, saisies et calculées
    saisir(page, 2, 4, '=NB.SI(A1:A4;">15")+RECHERCHEX(40;A1:A4;B1:B4)'); expect(cell(page, 2, 4)).to_have_text('10')
    assert page.locator('.dm-calc-head, .dm-calc-cell').count() == 0
    s = save(page, pid); rows = s['slides'][0]['elements'][0]['content']['rows']
    assert rows[2]['cells']['c3']['formula']['expr'] == '=MEDIANE(B1:B4)' and rows[1]['cells']['c4']['value'] == 10
    assert 'dm-calc' not in str(s)
    calc(page, True); expect(cell(page, 2, 4)).to_have_text('10')
