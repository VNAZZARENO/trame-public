"""P11-28 — Ctrl+V conserve la formule telle qu'écrite (aucune translation des références).

Vrai Workspace, données synthétiques, formules lues dans le projet enregistré (pas seulement affichées).
"""
import pytest
from test_p6_batch02_fx import calcul  # noqa: F401  (barre fx masquée en Calcul OFF)
from test_p7_collage_special import (  # noqa: F401
    trame, setup, formula, special, toast, cells, reload, save, tables, cell, copy_range, paste_current, app)


def test_reference_case_formula_kept_exactly_undo_redo_f5(app):
    page, pid = setup(app); calcul(page, True)                      # t1 : colonne A = 1, 5, 9, 13
    formula(page, 't1', 'r4', 'c1', '=A3+A2')   # 9 + 5 = 14
    assert cells(tables(save(page, pid))[1], 3, 0)['value'] == 14
    before = tables(save(page, pid))
    copy_range(page, 't1', 'r4', 'c1', 'r4', 'c1')
    cell(page, 't1', 'r4', 'c2').click()
    paste_current(page)
    after = tables(save(page, pid))
    pasted = cells(after[1], 3, 1)
    assert pasted['formula']['expr'] == '=A3+A2' and pasted['value'] == 14   # jamais =B3+B2 / #DONNEE!
    assert cells(after[1], 3, 0)['formula']['expr'] == '=A3+A2'              # source intacte
    page.keyboard.press('Control+z'); assert tables(save(page, pid)) == before
    page.keyboard.press('Control+y'); assert tables(save(page, pid)) == after
    reload(page)
    assert tables(save(page, pid)) == after


def test_range_with_relative_absolute_mixed_refs_between_tables(app):
    page, pid = setup(app); calcul(page, True)
    formula(page, 't0', 'r1', 'c3', '=A1+$B$2')
    formula(page, 't0', 'r2', 'c3', '=$A1+B$2+A1')
    src = cells(tables(save(page, pid))[0], 1, 2)['formula']['expr']
    copy_range(page, 't0', 'r1', 'c3', 'r2', 'c3')
    cell(page, 't1', 'r2', 'c3').click()
    paste_current(page)
    t1 = tables(save(page, pid))[1]
    assert cells(t1, 1, 2)['formula']['expr'] == '=A1+$B$2' and cells(t1, 2, 2)['formula']['expr'] == '=$A1+B$2+A1'
    # recalculées dans le contexte de la destination (A1=1, B2=6, A3 = 9 ; pas de lien inter-tableaux)
    assert cells(t1, 1, 2)['value'] == 1 + 6 and cells(t1, 2, 2)['value'] == 1 + 6 + 1
    assert src == '=$A1+B$2+A1'


def test_source_and_dest_modes_keep_formula_formulas_mode_still_shifts(app):
    page, pid = setup(app); calcul(page, True)
    formula(page, 't1', 'r4', 'c1', '=A3+A2')
    copy_range(page, 't1', 'r4', 'c1', 'r4', 'c1')
    for mode, expected in (('source', '=A3+A2'), ('dest', '=A3+A2'), ('formulas', '=B3+B2')):
        cell(page, 't1', 'r4', 'c2').click()
        special(page, mode)
        toast(page, 'collé')
        assert cells(tables(save(page, pid))[1], 3, 1)['formula']['expr'] == expected, mode
