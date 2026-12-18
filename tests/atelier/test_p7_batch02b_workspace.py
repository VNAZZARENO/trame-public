"""P6-11 batch 02B dans le vrai Workspace (serveur FastAPI temporaire, capacité trame-calc-1 activée sur CE serveur,
données synthétiques, DataLoader factice) : RECHERCHEX sans casse, 0,3 calculé par 0,1+0,2, erreur dans une cellule non
pertinente, MEDIANE et ECARTYPE.STANDARD à plusieurs arguments, INDEX sur une ligne, NB.SI avec jokers et « <> »,
modification d'une source, recalcul en chaîne, Undo/Redo, sauvegarde et F5, mode Calcul OFF, cellule fusionnée.
Attendus calculés en Python (statistics, Fraction), jamais par le moteur TRAME."""
import math
import os
import statistics
from fractions import Fraction

from playwright.sync_api import expect

from test_calc_mode import trame, calc  # noqa: F401
from test_p5_batch3_clipboard import app, save  # noqa: F401
from test_p6_batch02_fx import cell, fx
from test_p6_batch03_return_trial import project

LAYOUT = {'x': .05, 'y': .12, 'width': .9, 'height': .5, 'rotation': 0}


def saisir(page, r, c, texte):
    cell(page, r, c).click(); fx(page).fill(texte); page.keyboard.press('Enter')


def cellule(projet, r, c):
    return projet['slides'][0]['elements'][0]['content']['rows'][r - 1]['cells']['c%d' % c]


def test_correctifs_dans_le_workspace(app):
    page, pid = app([{'rows': 6, 'cols': 6, 'values': [[None] * 6 for _ in range(6)], 'layout': LAYOUT}])
    cell(page, 1, 1).click(); calc(page, True)
    noms = ['Microsoft', 'Apple', 'FUND_A', 'Paris']; montants = [10, 20, 30, 40]
    for i in range(4):
        saisir(page, i + 1, 1, noms[i]); saisir(page, i + 1, 2, str(montants[i]))
    saisir(page, 1, 3, '=0,1+0,2'); saisir(page, 2, 3, '0,5'); saisir(page, 3, 3, '=1/0'); saisir(page, 4, 3, '7')
    saisir(page, 1, 4, '=EQUIV(0,3;C1:C2;0)')                        # P2 : 0,30000000000000004 reconnu
    saisir(page, 2, 4, '=RECHERCHEX(0,3;C1:C2;B1:B2)')
    saisir(page, 3, 4, '=RECHERCHEX("MICROSOFT";A1:A4;B1:B4)')       # P1
    saisir(page, 4, 4, '=RECHERCHEX("paris";A1:A4;C1:C4)')           # P4 : C3 en erreur, non renvoyée
    saisir(page, 5, 4, '=MEDIANE(B1:B2;B3;B4)')                      # P6
    saisir(page, 6, 4, '=ECARTYPE.STANDARD(B1:B2;B3:B4)')
    saisir(page, 1, 5, '=INDEX(A1:B1;2)')                            # P6 : une ligne, un indice
    saisir(page, 2, 5, '=NB.SI(A1:A4;"p*")')                         # P6 : joker, sans casse
    saisir(page, 3, 5, '=NB.SI(B1:B4;"<>20")')                       # P7
    saisir(page, 4, 5, '=E2*100+D1')                                 # dépendance de second niveau
    saisir(page, 5, 5, '=RECHERCHEX("FUND_A";A1:A4;C1:C4)')             # cellule renvoyée (C3) en erreur : propagée
    p = save(page, pid)
    v = lambda r, c: cellule(p, r, c)['value']
    assert cellule(p, 1, 3)['value'] == 0.1 + 0.2 != 0.3                 # valeur stockée NON arrondie
    assert v(1, 4) == 1 and v(2, 4) == 10 and v(3, 4) == 10 and v(4, 4) == 7
    assert v(5, 4) == float(statistics.median(montants)) == 25
    assert abs(v(6, 4) - math.sqrt(float(statistics.variance([Fraction(x) for x in montants])))) < 1e-14
    assert v(1, 5) == 10 and v(2, 5) == 2 and v(3, 5) == 3 and v(4, 5) == 201
    assert v(5, 5) is None and cellule(p, 5, 5)['formula']['error'] == '#DIV/0!'
    expect(cell(page, 4, 4)).to_have_text('7'); expect(cell(page, 5, 5)).to_have_text('#DIV/0!')
    # modification des sources et recalcul en chaîne
    saisir(page, 1, 1, 'microsoft'); saisir(page, 1, 2, '15')
    expect(cell(page, 3, 4)).to_have_text('15'); expect(cell(page, 2, 4)).to_have_text('15')
    saisir(page, 3, 1, 'XYZ'); expect(cell(page, 2, 5)).to_have_text('1'); expect(cell(page, 4, 5)).to_have_text('101')
    p = save(page, pid)
    assert cellule(p, 5, 4)['value'] == float(statistics.median([15, 20, 30, 40])) and cellule(p, 4, 5)['value'] == 101
    # Undo / Redo
    page.keyboard.press('Escape'); page.locator('.dm-workspace-canvas').click(position={'x': 5, 'y': 5})
    page.keyboard.press('Control+z'); expect(cell(page, 4, 5)).to_have_text('201')
    page.keyboard.press('Control+y'); expect(cell(page, 4, 5)).to_have_text('101')
    # sauvegarde puis F5
    saved = save(page, pid); page.reload(); page.wait_for_selector('.dm-workspace-slide [data-dm-element-id="t0"]')
    cell(page, 4, 4).click(); expect(fx(page)).to_have_value('=RECHERCHEX("paris";A1:A4;C1:C4)')
    assert project(page, pid)['slides'] == saved['slides']
    expect(cell(page, 1, 4)).to_have_text('1'); expect(cell(page, 4, 4)).to_have_text('7')
    if os.environ.get('TRAME_CAPTURES'):
        page.screenshot(path=os.path.join(os.environ['TRAME_CAPTURES'], 'p6-11_02b_workspace_apres_f5.png'))
    # mode Calcul OFF : saisie et calcul conservés
    calc(page, False)
    saisir(page, 6, 1, '=NB.SI(A1:A4;"<>")'); expect(cell(page, 6, 1)).to_have_text('4')
    saisir(page, 6, 2, '=EQUIV(0,5;C1:C3;0)'); expect(cell(page, 6, 2)).to_have_text('2')   # exacte, erreur C3 après : ignorée
    saisir(page, 6, 3, '=EQUIV(0,3;C1:C3;0)'); expect(cell(page, 6, 3)).to_have_text('#DIV/0!')   # C1 seulement proche :
    # non définitive (une valeur exacte pourrait suivre), l'erreur C3 rencontrée ensuite est donc propagée
    calc(page, True); expect(cell(page, 6, 1)).to_have_text('4')


def test_index_une_ligne_sur_cellule_fusionnee(app):
    page, pid = app([{'rows': 3, 'cols': 4, 'values': [[1, 2, None, None], [3, 4, None, None], [30, None, None, None]],
                      'layout': LAYOUT, 'merges': [{'rowKey': 'r3', 'columnKey': 'c1', 'rowSpan': 1, 'colSpan': 2}]}])
    cell(page, 1, 1).click(); calc(page, True)
    saisir(page, 1, 3, '=INDEX(A3:B3;1)'); expect(cell(page, 1, 3)).to_have_text('30')            # origine de la fusion
    saisir(page, 2, 3, '=INDEX(A3:B3;2)'); expect(cell(page, 2, 3)).to_have_text('#DONNEE!')      # cellule couverte (P5)
    saisir(page, 3, 4, '=INDEX(A1:B2;2)'); expect(cell(page, 3, 4)).to_have_text('#VALEUR!')      # 2D : ambigu, refusé
    saisir(page, 1, 4, '=INDEX(A1:B1;1,5)'); expect(cell(page, 1, 4)).to_have_text('#VALEUR!')    # indice non entier
    p = save(page, pid)
    assert cellule(p, 1, 3)['value'] == 30 and cellule(p, 2, 3)['formula']['error'] == '#DONNEE!'
