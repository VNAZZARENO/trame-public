"""Correctif mode Calcul : tableau VIERGE inséré par le ruban, nombres saisis au clavier, formule par clics.
Reproduit le #VALEUR! constaté en recette (« 10 » saisi dans une cellule vide restait du texte) ; barre fx compacte ;
repères A1/B2 dans chaque cellule en Calcul ON. Vrai Workspace, vrai moteur (trame-calc-1), données synthétiques."""
import pytest
from playwright.sync_api import expect

from test_calc_mode import trame, calc  # noqa: F401
from test_p5_batch3_clipboard import app, save  # noqa: F401
from test_p6_batch02_fx import fx
from test_p6_batch03_return_trial import project


def td(page, r, c):
    return page.locator(f'.dm-workspace-slide table tbody tr:nth-child({r}) td:nth-child({c})')


def table(page, pid):
    return next(e for e in project(page, pid)['slides'][0]['elements'] if e['kind'] == 'table')


def valeur(page, pid, r, c):
    t = table(page, pid)
    return t['content']['rows'][r - 1]['cells'][t['content']['columns'][c - 1]['columnKey']]


def fmt(page, pid, r, c):
    t = table(page, pid); rk, ck = t['content']['rows'][r - 1]['rowKey'], t['content']['columns'][c - 1]['columnKey']
    return ((t['style'].get('cellStyles') or {}).get(rk) or {}).get(ck, {}).get('format') or (t['style']['columnStyles'].get(ck) or {}).get('format')


def vierge(app):
    page, pid = app()
    page.get_by_role('tab', name='Insertion').click()
    page.locator('.dm-workspace-ribbon').get_by_role('button', name='Tableau', exact=True).click()
    page.locator(".dm-tablegrid__cell[data-c='4'][data-r='4']").click()
    expect(page.locator('.dm-workspace-slide table tbody tr')).to_have_count(4)
    page.keyboard.press('Escape')
    return page, pid


def saisir(page, r, c, texte):   # saisie au clavier directement dans la cellule (parcours utilisateur ordinaire)
    td(page, r, c).click(); page.keyboard.type(texte); page.keyboard.press('Enter')


def formule(page, r, c, op):     # « = », clic A1, opérateur, clic A2, Entrée
    td(page, r, c).click(); page.keyboard.press('=')
    td(page, 1, 1).click(); page.keyboard.type(op); td(page, 2, 1).click()
    expect(fx(page)).to_have_value('=A1' + op + 'A2'); page.keyboard.press('Enter')


def test_tableau_vierge_dix_plus_dix(app):
    page, pid = vierge(app)
    saisir(page, 1, 1, '10'); saisir(page, 2, 1, '10')
    expect(td(page, 2, 1)).to_have_text('10'); save(page, pid)
    assert valeur(page, pid, 1, 1)['value'] == 10 and valeur(page, pid, 2, 1)['value'] == 10    # nombres, pas « 10 » texte
    calc(page, True)
    formule(page, 2, 2, '+')
    expect(td(page, 2, 2)).to_have_text('20'); save(page, pid)
    b2 = valeur(page, pid, 2, 2)
    assert b2['value'] == 20 and b2['formula']['expr'] == '=A1+A2' and b2['formula']['error'] is None
    assert fmt(page, pid, 2, 2)['kind'] == 'number'                                       # format Nombre automatique
    assert fmt(page, pid, 1, 1)['kind'] == 'text'                                         # sources : format inchangé
    for op, attendu in (('-', '0'), ('*', '100'), ('/', '1'), ('+', '20')):
        formule(page, 2, 2, op); expect(td(page, 2, 2)).to_have_text(attendu)
    saisir(page, 1, 1, '15'); expect(td(page, 2, 2)).to_have_text('25')                  # recalcul
    page.keyboard.press('Escape'); page.locator('.dm-workspace-canvas').click(position={'x': 5, 'y': 5})
    page.keyboard.press('Control+z'); expect(td(page, 2, 2)).to_have_text('20')
    page.keyboard.press('Control+y'); expect(td(page, 2, 2)).to_have_text('25')
    saved = save(page, pid); page.reload(); page.wait_for_selector('.dm-workspace-slide table')
    expect(td(page, 2, 2)).to_have_text('25'); td(page, 2, 2).click(); expect(fx(page)).to_have_value('=A1+A2')
    assert project(page, pid)['slides'] == saved['slides']


def test_saisies_numeriques_et_textes(app):
    page, pid = vierge(app); calc(page, True)
    for texte, attendu in (('10,5', 10.5), ('-10', -10), ('0', 0)):
        saisir(page, 1, 1, texte); saisir(page, 2, 1, '10'); save(page, pid)
        assert valeur(page, pid, 1, 1)['value'] == attendu
    saisir(page, 1, 1, '10,5'); formule(page, 2, 2, '+'); expect(td(page, 2, 2)).to_have_text('20,5')
    save(page, pid); assert fmt(page, pid, 1, 1) == {'kind': 'number', 'decimals': 1, 'currency': None}   # « 10,5 » affiché tel quel
    saisir(page, 1, 1, 'Perf.'); save(page, pid)                                          # P11-17 : plus de refus, la cellule bascule en Texte
    assert valeur(page, pid, 1, 1)['value'] == 'Perf.' and fmt(page, pid, 1, 1)['kind'] == 'text'
    saisir(page, 1, 1, '10,5'); expect(td(page, 1, 1)).to_have_text('10,5')               # nombre ressaisi : valeur numérique de nouveau
    saisir(page, 3, 1, 'Perf.')                                                          # texte métier : jamais converti
    td(page, 3, 2).click(); fx(page).fill('=A3+A2'); page.keyboard.press('Enter')
    expect(td(page, 3, 2)).to_have_text('#VALEUR!')                                      # erreur explicite
    save(page, pid); assert valeur(page, pid, 3, 1)['value'] == 'Perf.' and valeur(page, pid, 1, 1)['value'] == 10.5
    for texte in ('00123', '1.234', '10 %'):                                            # ambigus ou avec unité : gardés en texte
        saisir(page, 4, 1, texte); save(page, pid); assert valeur(page, pid, 4, 1)['value'] == texte
    saisir(page, 3, 1, '12'); save(page, pid)                                            # nouvelle saisie numérique sur un texte
    assert valeur(page, pid, 3, 1)['value'] == 12; expect(td(page, 3, 2)).to_have_text('22')


def test_format_automatique_sans_effacer_les_formules_dependantes(app):
    page, pid = vierge(app); calc(page, True)
    saisir(page, 1, 1, '10')
    td(page, 1, 2).click(); fx(page).fill('=A1*2'); page.keyboard.press('Enter')
    td(page, 2, 2).click(); fx(page).fill('=B1+1'); page.keyboard.press('Enter')
    expect(td(page, 2, 2)).to_have_text('21')
    td(page, 1, 2).click(); fx(page).fill('=B2+1'); page.keyboard.press('Enter')       # cycle : les deux formules restent
    expect(td(page, 1, 2)).to_have_text('#CYCLE!'); expect(td(page, 2, 2)).to_have_text('#CYCLE!')
    save(page, pid); assert valeur(page, pid, 2, 2)['formula']['expr'] == '=B1+1'
    td(page, 1, 3).click(); fx(page).fill('=SOMME(A1;5)'); page.keyboard.press('Enter')  # fonction : format existant conservé
    expect(td(page, 1, 3)).to_have_text('15'); save(page, pid); assert fmt(page, pid, 1, 3)['kind'] == 'text'


def test_barre_compacte_et_reperes_dans_les_cellules(app):
    page, pid = vierge(app); saisir(page, 1, 1, '10'); td(page, 1, 1).click()
    bar = page.locator('.dm-fx')
    for sel in ('.dm-fx__apply', '.dm-fx__cancel', '.dm-fx__calculate', '.dm-fx__pick', '.dm-fx__range', '.dm-fx__format'):
        expect(bar.locator(sel)).to_be_hidden()
    expect(bar.locator('.dm-fx__help select')).to_be_visible()                          # Phase 8 E1 : menu des 35 fonctions, même ligne
    h = bar.bounding_box()['height']; assert h < 50                                      # une seule ligne
    expect(page.locator('.dm-fx__address')).to_be_visible(); expect(page.locator('.dm-fx__symbol')).to_be_visible()
    calc(page, True)
    refs = page.locator('.dm-calc-cell')
    assert refs.all_text_contents()[:5] == ['A1', 'B1', 'C1', 'D1', 'A2'] and refs.count() == 16
    for r, c, a in ((1, 1, 'A1'), (2, 2, 'B2'), (4, 3, 'C4')):                           # coin supérieur gauche de sa cellule
        box, ref = td(page, r, c).bounding_box(), page.locator('.dm-calc-cell', has_text=a).first.bounding_box()
        assert 0 <= ref['x'] - box['x'] < 6 and 0 <= ref['y'] - box['y'] < 6 and ref['width'] < box['width'] / 2
    avant = [td(page, 1, c).bounding_box() for c in (1, 2)]
    expect(td(page, 1, 1)).to_have_text('10')                                            # valeur intacte, dimensions intactes
    calc(page, False); assert page.locator('.dm-calc-cell').count() == 0
    assert [td(page, 1, c).bounding_box() for c in (1, 2)] == avant
    calc(page, True); page.locator('select:has(option[value="fit"])').select_option('2')     # zoom 200 % : suivi
    box, ref = td(page, 2, 2).bounding_box(), page.locator('.dm-calc-cell', has_text='B2').first.bounding_box()
    assert 0 <= ref['x'] - box['x'] < 8 and 0 <= ref['y'] - box['y'] < 8
    # erreur : indication compacte sur la même ligne
    td(page, 3, 3).click(); fx(page).click(); page.keyboard.type('=A1+'); page.keyboard.press('Enter')   # saisie dans la barre (clic)
    msg = page.locator('.dm-fx__message'); expect(msg).to_contain_text('Formule invalide'); expect(msg).to_be_visible()
    assert bar.bounding_box()['height'] < 50
    page.keyboard.press('Escape'); expect(fx(page)).to_have_value('')
    s = save(page, pid); assert 'dm-calc' not in str(s) and 'A1' not in str(table(page, pid)['content'])


def test_identifiants_entiers_hors_precision_js_restent_texte(app):
    """Une saisie en Texte ne doit pas perdre des chiffres en devenant un Number."""
    page, pid = vierge(app)
    cases = [('12345678901234567', '12345678901234567'),
             ('9007199254740993', '9007199254740993'),
             ('9007199254740991', 9007199254740991)]
    for r, (typed, expected) in enumerate(cases, 1):
        if r == 2:
            td(page, r, 1).click(); fx(page).fill(typed); page.keyboard.press('Enter')
        else:
            saisir(page, r, 1, typed)
        save(page, pid)
        assert valeur(page, pid, r, 1)['value'] == expected
        assert fmt(page, pid, r, 1)['kind'] == 'text'
    page.reload(); page.wait_for_selector('.dm-workspace-slide table')
    for r, (_, expected) in enumerate(cases, 1):
        assert valeur(page, pid, r, 1)['value'] == expected
