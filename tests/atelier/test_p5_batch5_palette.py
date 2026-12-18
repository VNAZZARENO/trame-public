"""P5-16: one shared color picker, real model/history/save and SVG checks."""
import copy
import re

from aides_ruban import ouvrir_palette, choisir_couleur
from test_p5_batch5_ergonomie import app, clipboard_app, trame, node, select, elements  # noqa: F401
from test_p5_batch3_clipboard import save, cell


def shared_palette(page):
    p = page.locator('.dm-palette')
    p.get_by_role('button', name='Palette Actuelle', exact=True).wait_for()
    colors = p.get_by_role('group', name='Couleurs du thème', exact=True).locator('[data-color]').evaluate_all('(ns)=>ns.slice(0,10).map(n=>n.dataset.color)')
    assert colors == ['#FFFFFF', '#101828', '#F2F4F7', '#344054', '#1D4274', '#24528F', '#028282', '#CC9017', '#96174B', '#1BAF7A']
    return p


def customize(page, eid='chart'):
    select(page, eid)
    node(page, eid).click(button='right', position={'x': 20, 'y': 20})
    page.locator('.dm-workspace-menu__label').filter(has_text=re.compile('^Ouvrir Personnaliser$')).click()
    page.locator('.dm-panel-customize [data-dm-section=colors]').click()


def field(page, path):
    return page.locator(f'.dm-panel-customize [data-dm-path="{path}"]')


def test_p516_e_common_text_cell_border_shape_and_custom_f5(app):
    page, pid = app()
    before = save(page, pid)
    for eid, label, color in [('text', 'Couleur du texte', '#028282'), ('shape', 'Remplissage', '#96174B')]:
        select(page, eid)
        ouvrir_palette(page, label)
        p = shared_palette(page)
        p.locator(f'[data-color="{color}"]').first.click()
        after = save(page, pid)
        expected = copy.deepcopy(before)
        e = next(e for e in expected['slides'][0]['elements'] if e['elementId'] == eid)
        e['style']['color' if eid == 'text' else 'fill'] = color
        assert after['slides'] == expected['slides']
        page.keyboard.press('Control+z')
        assert save(page, pid)['slides'] == before['slides']
    cell(page, 't0', 'r1', 'c1').click()
    ouvrir_palette(page, 'Remplissage')
    shared_palette(page).locator('[data-color="#CC9017"]').first.click()
    filled = save(page, pid)
    expected = copy.deepcopy(before)
    elements(expected)['t0']['style'].setdefault('cellStyles', {}).setdefault('r1', {}).setdefault('c1', {})['background'] = '#CC9017'
    assert filled['slides'] == expected['slides']
    cell(page, 't0', 'r1', 'c1').click()
    ouvrir_palette(page, 'Couleur des bordures')
    shared_palette(page).locator('[data-color="#028282"]').first.click()
    bordered = save(page, pid)
    assert elements(bordered)['t0']['content'] == elements(before)['t0']['content']
    assert elements(bordered)['t0']['bindings'] == elements(before)['t0']['bindings']
    assert elements(bordered)['t0']['style']['cellStyles']['r1']['c1']['background'] == '#CC9017'
    assert '#028282' in str(elements(bordered)['t0']['style'])
    assert {k:v for k,v in elements(bordered).items() if k != 't0'} == {k:v for k,v in elements(before).items() if k != 't0'}
    page.keyboard.press('Control+z')
    assert save(page, pid)['slides'] == filled['slides']
    page.keyboard.press('Control+y')
    assert save(page, pid)['slides'] == bordered['slides']
    page.reload()
    page.wait_for_selector('.dm-workspace-slide')
    assert save(page, pid)['slides'] == bordered['slides']
    # Existing custom colors are represented without being replaced by a palette member.
    select(page, 'shape')
    ouvrir_palette(page, 'Remplissage')
    assert page.locator('.dm-palette__hex').input_value() == '#A1B2C3'
    page.keyboard.press('Escape')
    choisir_couleur(page, 'Remplissage', '#ABCDEF')
    custom = save(page, pid)
    assert elements(custom)['shape']['style']['fill'] == '#ABCDEF'
    assert elements(custom)['text'] == elements(before)['text']
    assert elements(custom)['chart'] == elements(before)['chart']
    page.reload()
    page.wait_for_selector('.dm-workspace-slide')
    assert save(page, pid)['slides'] == custom['slides']


def test_p516_f_chart_one_series_legend_history_custom_reload(app):
    page, pid = app()
    before = save(page, pid)
    customize(page)
    f = field(page, 'style.seriesStyles.s1.color')
    assert f.locator('.dm-panel-color__hex').input_value() == '#123456'
    f.get_by_role('button', name='Couleur — palette Trame', exact=True).click()
    p = shared_palette(page)
    assert p.locator('.dm-palette__hex').input_value() == '#123456'
    # Opening or closing the picker never changes the presentation.
    page.keyboard.press('Escape')
    assert save(page, pid)['slides'] == before['slides']
    customize(page)
    field(page, 'style.seriesStyles.s1.color').get_by_role('button').click()
    shared_palette(page).locator('[data-color="#028282"]').first.click()
    assert node(page, 'chart').locator('path[stroke="#028282"]').count() > 0
    assert node(page, 'chart').locator('.dm-workspace-chart__legend [stroke="#028282"]').count() > 0
    after = save(page, pid)
    expected = copy.deepcopy(before)
    elements(expected)['chart']['style']['seriesStyles']['s1']['color'] = '#028282'
    assert after['slides'] == expected['slides']
    page.keyboard.press('Control+z')
    assert save(page, pid)['slides'] == before['slides']
    page.keyboard.press('Control+y')
    assert save(page, pid)['slides'] == after['slides']
    page.reload()
    page.wait_for_selector('.dm-workspace-slide')
    assert save(page, pid)['slides'] == after['slides']
    customize(page)
    field(page, 'style.seriesStyles.s1.color').get_by_role('button').click()
    p = shared_palette(page)
    p.get_by_role('button', name='Autres couleurs…', exact=True).click()
    p.locator('.dm-palette__hex').fill('#B1C2D3')
    p.locator('.dm-palette__hex').press('Enter')
    custom = save(page, pid)
    expected = copy.deepcopy(after)
    elements(expected)['chart']['style']['seriesStyles']['s1']['color'] = '#B1C2D3'
    assert custom['slides'] == expected['slides']
    page.reload()
    page.wait_for_selector('.dm-workspace-slide')
    assert save(page, pid)['slides'] == custom['slides']
    customize(page)
    # Chart bulk palettes also use the same catalog, not a separate hard-coded list.
    assert page.locator('.dm-panel-palette__label').all_text_contents() == ['Actuelle', 'Contraste', 'Standard']


def test_p516_g_pie_sector_custom_colors_and_catalog_presets(app):
    page, pid = app()
    page.evaluate("""async id=>{
      const p=await(await fetch('api/projets/'+id)).json();
      const e=DeckMaker.workspace.ops07.newChart(DeckMaker.utils.createElement('chart'),'pie');
      e.elementId='chart';e.layout=p.slides[0].elements.find(e=>e.elementId==='chart').layout;
      e.style.sliceStyles.p1.color='#13579B';e.style.sliceStyles.p2.color='#2468AC';
      p.slides[0].elements=p.slides[0].elements.map(x=>x.elementId==='chart'?e:x);
      const r=await fetch('api/projets/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,auteur:'Test',base:p.trame.revision})});
      if(!r.ok)throw Error(await r.text());
    }""", pid)
    page.reload()
    page.wait_for_selector('.dm-workspace-slide')
    before = save(page, pid)
    customize(page)
    field(page, 'style.sliceStyles.p1.color').get_by_role('button').click()
    p = shared_palette(page)
    assert p.locator('.dm-palette__hex').input_value() == '#13579B'
    p.locator('[data-color="#96174B"]').first.click()
    after = save(page, pid)
    expected = copy.deepcopy(before)
    elements(expected)['chart']['style']['sliceStyles']['p1']['color'] = '#96174B'
    assert after['slides'] == expected['slides']
    assert node(page, 'chart').locator('path[fill="#96174B"]').count() > 0
    assert node(page, 'chart').locator('.dm-workspace-chart__legend [fill="#96174B"]').count() > 0
    page.keyboard.press('Control+z')
    assert save(page, pid)['slides'] == before['slides']
    page.keyboard.press('Control+y')
    assert save(page, pid)['slides'] == after['slides']
    page.reload()
    page.wait_for_selector('.dm-workspace-slide')
    assert save(page, pid)['slides'] == after['slides']
    customize(page)
    page.locator('.dm-panel-palette[data-palette=contraste]').click()
    preset = save(page, pid)
    expected = copy.deepcopy(after)
    for key, color in zip(('p1', 'p2', 'p3'), ('#FFFFFF', '#101828', '#1D4274')):
        elements(expected)['chart']['style']['sliceStyles'][key]['color'] = color
    assert preset['slides'] == expected['slides']
    page.keyboard.press('Control+z')
    assert save(page, pid)['slides'] == after['slides']
