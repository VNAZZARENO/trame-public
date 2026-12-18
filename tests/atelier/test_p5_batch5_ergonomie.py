"""Batch 5: real workspace, temporary projects and synthetic DataLoader only."""
import copy
import math
import re

import pytest
from test_p5_batch3_clipboard import app as clipboard_app, save, cell
from test_phase5_sidebar_donnees import trame  # noqa: F401


@pytest.fixture
def app(clipboard_app):
    def start(locked=False):
        page, pid = clipboard_app([
            {'rows': 2, 'cols': 2, 'link': True,
             'layout': {'x': .06, 'y': .12, 'width': .32, 'height': .22, 'rotation': 0}},
            {'rows': 2, 'cols': 2,
             'layout': {'x': .06, 'y': .58, 'width': .32, 'height': .22, 'rotation': 0}},
        ])
        page.evaluate("""async([id,locked])=>{
          const p=await(await fetch('api/projets/'+id)).json(), U=DeckMaker.utils;
          ['chart','text','shape'].forEach((kind,i)=>{
            const e=U.createElement(kind);e.elementId=kind;e.name='Test '+kind;
            e.layout={x:.53,y:.06+i*.3,width:.28,height:.22,rotation:0};
            if(kind==='chart') {
              e.content.series[0].values=[1,2,3];
              e.content.series.push({...structuredClone(e.content.series[0]),seriesKey:'s2',label:'Seconde',bindingId:null,values:[3,2,1]});
              e.style.showLegend=true;
              e.style.seriesStyles.s1.color='#123456';
              e.style.seriesStyles.s2=structuredClone(e.style.seriesStyles.s1);e.style.seriesStyles.s2.color='#654321';
            }
            if(kind==='shape')e.style.fill='#A1B2C3';
            if(kind==='text')e.style.color='#456789';
            p.slides[0].elements.push(e);
          });
          if(locked)p.slides[0].elements.find(e=>e.elementId==='shape').locked=true;
          const other=U.createBlankSlide();other.elements.push(U.createElement('text'));p.slides.push(other);
          const r=await fetch('api/projets/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,auteur:'Test',base:p.trame.revision})});
          if(!r.ok)throw Error(await r.text());
        }""", [pid, locked])
        page.reload()
        page.wait_for_selector('.dm-workspace-slide [data-dm-element-id=t0]')
        page.set_default_timeout(7000)
        return page, pid
    return start


def node(page, eid):
    return page.locator(f'.dm-workspace-slide [data-dm-element-id="{eid}"]')


def select(page, *ids):
    page.keyboard.press('Escape')
    page.locator('.dm-workspace-canvas').click(position={'x': 5, 'y': 5})
    for i, eid in enumerate(ids):
        # Alt on tables selects the object; Ctrl extends the existing object selection.
        mods = (['Control'] if i else []) + (['Alt'] if eid.startswith('t') and eid[1:].isdigit() else [])
        node(page, eid).click(position={'x': 24, 'y': 24}, modifiers=mods)
    assert page.locator('.dm-workspace-slide .dm-workspace-el--selected').count() == len(ids)


def elements(p):
    return {e['elementId']: e for e in p['slides'][0]['elements']}


def drag_border(page, eid, dx=31, dy=19, modifiers=('Alt',), outside=11):
    n = node(page, eid)
    n.scroll_into_view_if_needed()
    b = n.bounding_box()
    x, y = b['x'] - outside, b['y'] + b['height'] * .28
    hit = page.evaluate('([x,y])=>document.elementFromPoint(x,y)?.closest("[data-dm-element-id]")?.dataset.dmElementId', [x, y])
    assert hit == eid, (eid, outside, hit)
    for mod in modifiers:
        page.keyboard.down(mod)
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + dx, y + dy, steps=6)
    page.mouse.up()
    for mod in reversed(modifiers):
        page.keyboard.up(mod)


def assert_moved(before, after, eid, dx, dy, slidebox):
    expected = copy.deepcopy(before)
    expected['layout']['x'] += dx / slidebox['width']
    expected['layout']['y'] += dy / slidebox['height']
    for key in ('x', 'y'):
        assert math.isclose(after['layout'][key], expected['layout'][key], abs_tol=1e-7)
        expected['layout'][key] = after['layout'][key]
    assert after == expected


def test_p515_c_contour_drag_objects_group_history_f5(app):
    page, pid = app()
    before = save(page, pid)
    select(page, 't0')
    box = page.locator('.dm-workspace-slide').bounding_box()
    drag_border(page, 't0')
    after = save(page, pid)
    assert_moved(elements(before)['t0'], elements(after)['t0'], 't0', 31, 19, box)
    assert {k: v for k, v in elements(after).items() if k != 't0'} == {k: v for k, v in elements(before).items() if k != 't0'}
    page.keyboard.press('Control+z')
    assert save(page, pid)['slides'] == before['slides']
    page.keyboard.press('Control+y')
    assert save(page, pid)['slides'] == after['slides']


    page.reload()
    page.wait_for_selector('.dm-workspace-slide')
    assert save(page, pid)['slides'] == after['slides']
    # Existing group movement: selected objects keep exactly the same relative offsets.
    select(page, 't0', 'chart')
    box = page.locator('.dm-workspace-slide').bounding_box()
    drag_border(page, 'chart', 23, 13)
    grouped = save(page, pid)
    for eid in ('t0', 'chart'):
        assert_moved(elements(after)[eid], elements(grouped)[eid], eid, 23, 13, box)
    page.keyboard.press('Control+z')
    assert save(page, pid)['slides'] == after['slides']
    for eid in ('text', 'shape'):
        select(page, eid)
        box = page.locator('.dm-workspace-slide').bounding_box()
        drag_border(page, eid, 17, 11, outside=7)
        assert_moved(elements(after)[eid], elements(save(page, pid))[eid], eid, 17, 11, box)
        page.keyboard.press('Control+z')
        assert save(page, pid)['slides'] == after['slides']
    select(page, 't0', 'chart')
    drag_border(page, 'chart', 3000, 0)
    limited = elements(save(page, pid))
    assert math.isclose(limited['chart']['layout']['x'] + limited['chart']['layout']['width'], 1, abs_tol=1e-7)
    assert math.isclose(limited['chart']['layout']['x'] - limited['t0']['layout']['x'], elements(after)['chart']['layout']['x'] - elements(after)['t0']['layout']['x'], abs_tol=1e-7)
    page.keyboard.press('Control+z')
    assert save(page, pid)['slides'] == after['slides']


def test_p515_d_zoom_handles_edit_modifiers_and_limits(app):
    page, pid = app()
    for scale in ('1', '1.5', '2'):
        page.get_by_label('Niveau de zoom de la slide').select_option(scale)
        select(page, 't0')
        initial = save(page, pid)
        select(page, 't0')
        node(page, 't0').scroll_into_view_if_needed()
        box = page.locator('.dm-workspace-slide').bounding_box()
        # Shift has no directional constraint for moving in the existing implementation.
        drag_border(page, 't0', 29, 17, modifiers=('Alt', 'Shift'))
        moved = save(page, pid)
        assert_moved(elements(initial)['t0'], elements(moved)['t0'], 't0', 29, 17, box)
        page.keyboard.press('Control+z')
        assert save(page, pid)['slides'] == initial['slides']
        select(page, 't0')
        # A plain click on the wider contour does not move or add history.
        b = node(page, 't0').bounding_box()
        page.mouse.click(b['x'] - 11, b['y'] + b['height'] * .28)
        assert save(page, pid)['slides'] == initial['slides']
        select(page, 't0')
        handle = node(page, 't0').locator('.dm-workspace-handle[data-dir=se]')
        b = handle.bounding_box()
        for key in ('Alt', 'Shift'):page.keyboard.down(key)
        page.mouse.move(b['x'] + b['width']/2, b['y'] + b['height']/2)
        page.mouse.down()
        page.mouse.move(b['x'] + b['width']/2 + 36, b['y'] + b['height']/2 + 23, steps=5)
        page.mouse.up()
        for key in ('Shift', 'Alt'):page.keyboard.up(key)
        resized = elements(save(page, pid))['t0']
        old = elements(initial)['t0']
        assert resized['layout']['width'] > old['layout']['width']
        # Existing resize coordinates are quantized to 4 decimal places.
        assert abs(resized['layout']['height'] - resized['layout']['width'] * old['layout']['height']/old['layout']['width']) <= .0001
        assert {k:v for k,v in resized.items() if k != 'layout'} == {k:v for k,v in old.items() if k != 'layout'}
        page.keyboard.press('Control+z')
        assert save(page, pid)['slides'] == initial['slides']
        cell(page, 't0', 'r2', 'c1').dblclick()
        page.keyboard.press('Control+a')
        page.keyboard.insert_text('Edition zoom ' + scale)
        page.keyboard.press('Escape')
        edited = save(page, pid)
        assert elements(edited)['t0']['content']['rows'][1]['cells']['c1']['value'] == 'Edition zoom ' + scale
        assert elements(edited)['t0']['layout'] == old['layout']
        page.keyboard.press('Control+z')
        assert save(page, pid)['slides'] == initial['slides']
    page.reload()
    page.wait_for_selector('.dm-workspace-slide')
    assert save(page, pid)['slides'] == initial['slides']


def test_p514_a_mixed_delete_atomic_history_f5(app):
    page, pid = app()
    before = save(page, pid)
    select(page, 't0', 't1', 'chart')
    page.keyboard.press('Delete')
    assert page.locator('.dm-workspace-slide .dm-workspace-el').count() == 2
    after = save(page, pid)
    assert elements(after) == {k: v for k, v in elements(before).items() if k in ('text', 'shape')}
    assert after['slides'][1:] == before['slides'][1:]
    page.keyboard.press('Control+z')
    assert save(page, pid)['slides'] == before['slides']
    assert page.locator('[data-ref=btnUndo]').is_disabled()
    page.keyboard.press('Control+y')
    assert save(page, pid)['slides'] == after['slides']
    page.reload()
    page.wait_for_selector('.dm-workspace-slide')
    assert save(page, pid)['slides'] == after['slides']


def test_p514_b_lock_cells_context_and_ribbon(app):
    page, pid = app(locked=True)
    before = save(page, pid)
    select(page, 't0', 'shape')
    page.keyboard.press('Delete')
    assert page.locator('.dm-workspace-toast__msg').filter(has_text='Aucun objet supprimé').count() > 0
    assert save(page, pid)['slides'] == before['slides']
    assert page.locator('[data-ref=btnUndo]').is_disabled()
    # Cell selection remains content deletion, with a single undo, not object deletion.
    cell(page, 't1', 'r1', 'c1').click()
    cell(page, 't1', 'r2', 'c2').click(modifiers=['Shift'])
    page.keyboard.press('Delete')
    cleared = save(page, pid)
    assert len(elements(cleared)) == 5
    assert all(c['value'] in ('', None) for r in elements(cleared)['t1']['content']['rows'] for c in r['cells'].values())
    assert elements(cleared)['t0'] == elements(before)['t0']
    page.keyboard.press('Control+z')
    assert save(page, pid)['slides'] == before['slides']
    # Context menu and ribbon share the same atomic object command.
    for entry in ('context', 'ribbon'):
        select(page, 't0', 'chart')
        if entry == 'context':
            node(page, 'chart').click(button='right', position={'x': 20, 'y': 20})
            page.locator('.dm-workspace-menu__label').filter(has_text=re.compile('^Supprimer$')).click()
        else:
            page.get_by_role('button', name='Supprimer', exact=True).click()
        assert set(elements(save(page, pid))) == {'t1', 'text', 'shape'}
        page.keyboard.press('Control+z')
        assert save(page, pid)['slides'] == before['slides']
    # The synthetic bound cell is still addressable by sidebar V3 after restoration.
    cell(page, 't0', 'r1', 'c2').click()
    cell(page, 't0', 'r1', 'c2').click(button='right')
    page.locator('.dm-workspace-menu__label').filter(has_text=re.compile('^Ouvrir Données$')).click()
    assert '108.31' in page.locator('.dm-tdp .dm-tdp-kv').inner_text()
    page.reload()
    page.wait_for_selector('.dm-workspace-slide')
    assert save(page, pid)['slides'] == before['slides']
