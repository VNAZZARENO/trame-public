"""P8-07 — formule saisie directement dans une cellule (8 - PHASE 8.md, BUG FEATURES N°7).

Vrai Workspace, vrai moteur (capacité trame-calc-1), serveur réel, DataLoader factice, données synthétiques.
« =… » tapé dans la cellule = formule (même chemin que la barre fx), sans activer le mode Calcul ; sans « = » : texte ;
barre fx synchronisée pendant la frappe (cellule → fx et fx → cellule) ; résultat affiché, formule conservée et rééditable ;
erreurs explicites ; recalcul ; Undo/Redo ; F5 ; liaisons DataLoader intactes.
"""
from playwright.sync_api import expect

from test_calc_mode import trame, calc  # noqa: F401
from test_p5_batch3_clipboard import app, save  # noqa: F401
from test_p6_batch02_fx import fx
from test_p6_batch03_return_trial import project
from test_calc_valeur import td, valeur, table


def grille(app):   # tableau vierge 6 × 4 inséré par le ruban (colonnes A à F : E2, E3, F2 comme dans la spécification)
    page, pid = app()
    page.get_by_role('tab', name='Insertion').click()
    page.locator('.dm-workspace-ribbon').get_by_role('button', name='Tableau', exact=True).click()
    page.locator(".dm-tablegrid__cell[data-c='6'][data-r='4']").click()
    expect(page.locator('.dm-workspace-slide table tbody tr')).to_have_count(4)
    expect(page.locator('.dm-workspace-slide table tbody tr:first-child td')).to_have_count(6)
    page.keyboard.press('Escape')
    return page, pid


def taper(page, r, c, texte):   # saisie au clavier directement dans la cellule, puis Entrée
    td(page, r, c).click(); page.keyboard.type(texte); page.keyboard.press('Enter')


def test_p8_07_formule_directe_synchro_fx_reedition_erreurs_recalcul_historique_f5(app):
    page, pid = grille(app)
    assert page.locator('[data-ref=btnCalc]').get_attribute('aria-checked') == 'false'    # mode Calcul NON activé
    taper(page, 2, 5, '10'); taper(page, 3, 5, '10')
    # Cellule → barre fx, caractère par caractère, avant toute validation
    td(page, 2, 6).click()
    for frappe, attendu in (('=', '='), ('E', '=E'), ('2', '=E2'), ('+', '=E2+'), ('E3', '=E2+E3')):
        page.keyboard.type(frappe)
        expect(fx(page)).to_have_value(attendu); expect(td(page, 2, 6)).to_have_text(attendu)
    expect(page.locator('.dm-fx__address')).to_have_text('F2')
    page.keyboard.press('Enter')
    expect(td(page, 2, 6)).to_have_text('20'); expect(fx(page)).to_have_value('=E2+E3')     # résultat ; formule dans fx
    save(page, pid)
    f2 = valeur(page, pid, 2, 6)
    assert f2['formula']['expr'] == '=E2+E3' and f2['value'] == 20 and f2['formula']['error'] is None
    # Sans « = » : texte brut, aucun calcul
    textes = ((1, 'E2+E3'), (2, 'SOMME(E2:E3)'), (3, 'Bonjour'))
    for c, texte in textes:
        taper(page, 1, c, texte); expect(td(page, 1, c)).to_have_text(texte)
    taper(page, 3, 6, '=SOMME(E2:E3)'); expect(td(page, 3, 6)).to_have_text('20')
    taper(page, 4, 6, '=E2/0'); expect(td(page, 4, 6)).to_have_text('#DIV/0!')               # erreur explicite
    taper(page, 4, 5, '=E2+')                                                                # syntaxe invalide : refus explicite
    expect(page.locator('.dm-workspace-toast').last).to_contain_text('Formule invalide')
    save(page, pid)
    for c, texte in textes:
        v = valeur(page, pid, 1, c); assert v['value'] == texte and 'formula' not in v
    f3, f4, e4 = valeur(page, pid, 3, 6), valeur(page, pid, 4, 6), valeur(page, pid, 4, 5)
    assert f3['formula']['expr'] == '=SOMME(E2:E3)' and f3['value'] == 20
    assert f4['formula']['expr'] == '=E2/0' and f4['formula']['error'] == '#DIV/0!' and f4['value'] is None
    assert 'formula' not in e4 and e4['value'] != '=E2+'                                     # jamais gardée en texte
    # Réédition : la cellule et la barre fx retrouvent la formule d'origine
    td(page, 2, 6).dblclick()
    expect(td(page, 2, 6)).to_have_text('=E2+E3'); expect(fx(page)).to_have_value('=E2+E3')
    page.keyboard.press('End'); page.keyboard.type('+E3'); expect(fx(page)).to_have_value('=E2+E3+E3')
    page.keyboard.press('Enter'); expect(td(page, 2, 6)).to_have_text('30'); expect(fx(page)).to_have_value('=E2+E3+E3')
    # Recalcul des dépendances
    taper(page, 2, 5, '15'); expect(td(page, 2, 6)).to_have_text('35'); expect(td(page, 3, 6)).to_have_text('25')
    # Undo / Redo
    page.keyboard.press('Escape'); page.locator('.dm-workspace-canvas').click(position={'x': 5, 'y': 5})
    page.keyboard.press('Control+z'); expect(td(page, 2, 6)).to_have_text('30')            # E2 revient à 10
    page.keyboard.press('Control+z'); expect(td(page, 2, 6)).to_have_text('20')            # formule d'origine
    save(page, pid); assert valeur(page, pid, 2, 6)['formula']['expr'] == '=E2+E3'
    page.keyboard.press('Control+y'); page.keyboard.press('Control+y'); expect(td(page, 2, 6)).to_have_text('35')
    # Calcul ON : « = » édite dans la cellule (décision finale) ; cellule et barre fx synchronisées pendant la frappe
    calc(page, True)
    td(page, 4, 4).click(); page.keyboard.press('='); page.keyboard.type('E2')
    expect(fx(page)).to_have_value('=E2'); expect(td(page, 4, 4)).to_have_text('=E2')
    page.keyboard.press('Escape'); expect(td(page, 4, 4)).not_to_have_text('=E2')             # Échap : cellule intacte
    td(page, 4, 4).dblclick(); page.keyboard.type('=E3*2'); page.keyboard.press('Enter')   # saisie directe en Calcul ON
    expect(td(page, 4, 4)).to_have_text('20')
    # Sauvegarde et F5
    saved = save(page, pid); page.reload(); page.wait_for_selector('.dm-workspace-slide table')
    expect(td(page, 2, 6)).to_have_text('35'); td(page, 2, 6).click(); expect(fx(page)).to_have_value('=E2+E3+E3')
    assert project(page, pid)['slides'] == saved['slides']
    assert valeur(page, pid, 4, 4)['formula']['expr'] == '=E3*2'


def test_p8_07_liaison_dataloader_intacte(app):
    page, pid = app([{'rows': 3, 'cols': 3, 'values': [[1, None, None], [2, None, None], [None, None, None]], 'link': True}])
    save(page, pid); avant = table(page, pid)
    assert avant['content']['rows'][0]['cells']['c2']['bindingId'] == 'financial-0'
    taper(page, 3, 3, '=A1+A2'); expect(td(page, 3, 3)).to_have_text('3')
    taper(page, 2, 3, '=B1*2')                                                               # référence à la cellule reliée
    save(page, pid); apres = table(page, pid)
    assert apres['bindings'] == avant['bindings']                                            # liaison DataLoader intacte
    assert apres['content']['rows'][0]['cells']['c2'] == avant['content']['rows'][0]['cells']['c2']
    c2 = apres['content']['rows'][1]['cells']['c3']
    assert c2['formula']['expr'] == '=B1*2' and abs(c2['value'] - 2 * avant['content']['rows'][0]['cells']['c2']['value']) < 1e-9
