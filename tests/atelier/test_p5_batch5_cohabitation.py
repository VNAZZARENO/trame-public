"""Final batch 5 journey: deletion, dragging, editing, colors and real persistence."""
import re
from playwright.sync_api import expect

from test_p5_batch5_palette import app, clipboard_app, trame, customize, field, shared_palette  # noqa: F401
from test_p5_batch5_ergonomie import node, select, elements, drag_border
from test_p5_batch3_clipboard import save, cell
from aides_ruban import ouvrir_palette


def test_batch5_final_cohabitation(app):
    page, pid = app()
    # A genuine synthetic chart binding; no financial value is fetched or replaced by color commands.
    page.evaluate("""async id=>{
      const p=await(await fetch('api/projets/'+id)).json();
      const b=p.slides[0].elements.find(e=>e.elementId==='chart').bindings[0];
      b.seriesId='fixture_fonds|ZZF01 XX|NAV';b.universeId='fixture_fonds';
      const r=await fetch('api/projets/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,auteur:'Test',base:p.trame.revision})});
      if(!r.ok)throw Error(await r.text());
    }""", pid)
    page.reload()
    page.wait_for_selector('.dm-workspace-slide')
    original = save(page, pid)
    # Actual editing and resizing coexist with the contour, without altering a bound neighbour.
    cell(page, 't1', 'r2', 'c1').dblclick()
    page.keyboard.press('Control+a')
    page.keyboard.insert_text('Cohabitation batch 5')
    page.keyboard.press('Escape')
    select(page, 't1')
    h = node(page, 't1').locator('.dm-workspace-handle[data-dir=se]').bounding_box()
    x, y = h['x'] + h['width']/2, h['y'] + h['height']/2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x+28, y+17, steps=5)
    page.mouse.up()
    select(page, 't0')
    drag_border(page, 't0', 27, 13)
    cell(page, 't0', 'r1', 'c2').click()
    ouvrir_palette(page, 'Remplissage')
    shared_palette(page).locator('[data-color="#CC9017"]').first.click()
    customize(page)
    field(page, 'style.seriesStyles.s1.color').get_by_role('button').click()
    shared_palette(page).locator('[data-color="#028282"]').first.click()
    formatted = save(page, pid)
    for eid in ('t0', 'chart'):
        assert elements(formatted)[eid]['content'] == elements(original)[eid]['content']
        assert elements(formatted)[eid]['bindings'] == elements(original)[eid]['bindings']
    assert formatted['slides'][1:] == original['slides'][1:]
    assert elements(formatted)['text'] == elements(original)['text']
    assert elements(formatted)['shape'] == elements(original)['shape']
    assert elements(formatted)['t1']['layout']['width'] > elements(original)['t1']['layout']['width']
    assert elements(formatted)['t1']['content']['rows'][1]['cells']['c1']['value'] == 'Cohabitation batch 5'
    cell(page, 't0', 'r1', 'c2').click()
    cell(page, 't0', 'r1', 'c2').click(button='right')
    page.locator('.dm-workspace-menu__label').filter(has_text=re.compile('^Ouvrir Données$')).click()
    assert '108.31' in page.locator('.dm-tdp .dm-tdp-kv').inner_text()
    select(page, 'shape', 'chart', 't0')
    page.keyboard.press('Delete')
    assert node(page, 't0').count() == node(page, 'chart').count() == node(page, 'shape').count() == 0
    assert page.locator('.dm-workspace-slide .dm-workspace-el--selected').count() == 0
    expect(page.locator('.dm-tdp')).to_have_count(0)  # le panneau se démonte après le rendu du canvas
    deleted = save(page, pid)
    assert elements(deleted) == {k: v for k, v in elements(formatted).items() if k in ('text', 't1')}
    assert deleted['slides'][1:] == formatted['slides'][1:]
    page.keyboard.press('Control+z')
    assert save(page, pid)['slides'] == formatted['slides']
    page.keyboard.press('Control+y')
    assert save(page, pid)['slides'] == deleted['slides']
    page.reload()
    page.wait_for_selector('.dm-workspace-slide')
    assert save(page, pid)['slides'] == deleted['slides']
