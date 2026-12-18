"""Cohabitation Sidebar / dimensions / actualisation, dans le vrai Workspace synthétique."""
from playwright.sync_api import expect

from test_calc_mode import trame  # noqa: F401
from test_p5_batch3_clipboard import app, save  # noqa: F401
from test_phase5_sidebar_donnees import sidebar, ouvrir_sidebar_clic_droit, cellule as mini_cellule
from test_p12_15_dimensions_tableaux import specs, metier, hts
from test_p12_15_micropatch_v249 import observer, actualiser, projet, table, debut


def test_sidebar_brouillon_dimension_et_actualisation_concurrente(app):
    page, pid = app(specs(rows=3, cols=3, link=True))
    observer(page)
    ouvrir_sidebar_clic_droit(page, 't0')
    mini_cellule(page, 'L1C2').click()
    sidebar(page).locator('[data-act=dates]').click()
    page.wait_for_function("() => {const r=document.querySelector('.dm-ds [data-ds=result]'); return r && !/Lecture/.test(r.textContent);}")
    cur = debut(page)
    expect(sidebar(page)).to_have_attribute('data-step', 'dates')
    actualiser(page, 't0')
    concurrent = projet(page)
    expect(sidebar(page)).to_have_attribute('data-step', 'grid')
    cur.press('Escape')
    expect(page.locator('.dm-workspace-main--panel')).to_have_count(1)
    expect(sidebar(page)).to_have_attribute('data-step', 'grid')
    assert hts(table(projet(page))) == [None] * 3
    assert metier(table(projet(page))) == metier(table(concurrent))
    page.locator('[data-ref=btnUndo]').click()
    assert table(projet(page))['content']['rows'][0]['cells']['c2']['value'] == 108.31
    page.locator('[data-ref=btnRedo]').click()
    assert metier(table(projet(page))) == metier(table(concurrent))
    saved = table(save(page, pid))
    page.reload()
    page.wait_for_function('window.__dimws')
    assert table(projet(page)) == saved
