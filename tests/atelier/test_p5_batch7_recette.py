"""Final Phase 5 journey on real TRAME; mixed synthetic data, no real DataLoader."""
import copy

from playwright.sync_api import expect
from test_phase5_sidebar_donnees import ouvrir, trame, sidebar, enregistrer_et_lire  # noqa: F401
from test_p5_reporting_global import mixed, change_reporting, expected_refresh, same_content
from test_p5_batch3_clipboard import cell, save, copy_range, paste_current
from test_p5_batch5_ergonomie import node, drag_border, assert_moved
from test_p5_batch6_darkmode import theme, pixels
from test_p5_batch4_formats import percent, button, kind
from PIL import ImageChops


def object_selection(page, ids):
    page.keyboard.press('Escape')
    page.locator('.dm-workspace-canvas').click(position={'x':5,'y':5})
    for i, eid in enumerate(ids):
        n=node(page,eid)
        mods=(['Control'] if i else []) + (['Alt'] if 'dm-workspace-el--table' in n.get_attribute('class') else [])
        n.click(position={'x':20,'y':20},modifiers=mods)
    assert page.locator('.dm-workspace-slide .dm-workspace-el--selected').count()==len(ids)


def all_elements(p):
    return {e['elementId']:e for s in p['slides'] for e in s['elements']}


def test_final_recipe_multislide_reporting_formats_copy_objects_dark_f5(ouvrir):
    page,pid,ids,_=mixed(ouvrir)
    page.context.grant_permissions(['clipboard-read','clipboard-write'])
    page.evaluate("""async id=>{
      const p=await(await fetch('api/projets/'+id)).json(),U=DeckMaker.utils;
      const text=U.createElement('text'),shape=U.createElement('shape');
      text.elementId='final-text';text.layout={x:.05,y:.94,width:.3,height:.05,rotation:0};
      shape.elementId='final-shape';shape.layout={x:.85,y:.02,width:.08,height:.05,rotation:0};
      p.slides[0].elements.push(text,shape);
      const r=await fetch('api/projets/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,auteur:'Test',base:p.trame.revision})});
      if(!r.ok)throw Error(await r.text());
    }""",pid)
    page.reload()
    page.wait_for_selector('.dm-workspace-slide')
    theme(page,False)
    if page.locator('[data-ref=btnDetect]').get_attribute('aria-checked')=='true':page.locator('[data-ref=btnDetect]').click()
    initial=save(page,pid)
    while page.locator('.dm-workspace-toast__close').count():page.locator('.dm-workspace-toast__close').first.click()
    image=pixels(page)
    theme(page,True)
    assert ImageChops.difference(image,pixels(page)).getbbox() is None
    assert page.evaluate("id=>fetch('api/projets/'+id).then(r=>r.json())",pid)==initial
    # Numeric input is explicit; the percent switch must restore the exact preceding format.
    cell(page,ids[1],'r1','c2').click()
    page.get_by_role('tab',name='Accueil',exact=True).click()
    kind(page,'number')
    cell(page,ids[1],'r1','c2').dblclick()
    page.keyboard.press('Control+a');page.keyboard.insert_text('1234,567891');page.keyboard.press('Escape')
    formatted=save(page,pid)
    cell(page,ids[1],'r1','c2').click()
    percent(page).click();button(page,'Ajouter une décimale').click();button(page,'Ajouter une décimale').click()
    assert cell(page,ids[1],'r1','c2').inner_text()=='1\u202f234,5679\u202f%'
    percent(page).click()
    assert save(page,pid)['slides']==formatted['slides']
    assert all_elements(formatted)[ids[1]]['content']['rows'][0]['cells']['c2']['value']==1234.567891
    # Real Grille -> Dates operation, including global cross-slide refresh from a selected fixed cell.
    change_reporting(page,ids[0],'L1C2')
    sidebar(page).locator('[data-act=apply]').click()
    page.wait_for_selector('.dm-tdp[data-step=grid]')
    reported=save(page,pid)
    same_content(reported,expected_refresh(formatted,ids))
    for e in all_elements(reported).values():
        for b in e['bindings']:
            if b.get('observation'):assert b['observation']['observed']<=b['observation']['requested']
    page.keyboard.press('Control+z')
    same_content(save(page,pid),formatted)
    page.keyboard.press('Control+y')
    same_content(save(page,pid),reported)
    # Native clipboard carries an explicitly copied financial cell to the manual table on another slide.
    page.evaluate("""()=>{window.__copyEvents=[];window.__pasteEvents=[];
      window.addEventListener('copy',e=>__copyEvents.push({trusted:e.isTrusted,html:e.clipboardData.getData('text/html')}));
      document.addEventListener('paste',e=>__pasteEvents.push({trusted:e.isTrusted}),true);} """)
    copy_range(page,ids[0],'r1','c1','r1','c1')
    page.locator('.dm-workspace-thumbs__list .dm-workspace-thumb').nth(1).click()
    cell(page,ids[3],'r2','c1').click();paste_current(page)
    copied=save(page,pid)
    source=all_elements(reported)[ids[0]]
    target=all_elements(copied)[ids[3]]
    old=all_elements(reported)[ids[3]]
    assert target['content']['rows'][1]['cells']['c1']['value']==107.31
    binding=next(b for b in target['bindings'] if b.get('seriesId'))
    original=next(b for b in source['bindings'] if b['bindingId']==source['content']['rows'][0]['cells']['c1']['bindingId'])
    assert binding['bindingId']!=original['bindingId']
    assert {k:v for k,v in binding.items() if k!='bindingId'}=={k:v for k,v in original.items() if k!='bindingId'}
    assert target['content']['rows'][0]==old['content']['rows'][0]
    assert all_elements(copied)[ids[0]]==source
    # Move a heterogeneous selection and delete it atomically; the second slide must remain exact.
    page.locator('.dm-workspace-thumbs__list .dm-workspace-thumb').nth(0).click()
    chart=next(e['elementId'] for e in copied['slides'][0]['elements'] if e['kind']=='chart' and any(b.get('seriesId') for b in e['bindings']))
    selected=[ids[0],chart,'final-shape']
    object_selection(page,selected)
    node(page,ids[0]).scroll_into_view_if_needed()
    box=page.locator('.dm-workspace-slide').bounding_box()
    drag_border(page,ids[0],17,11)
    moved=save(page,pid)
    for eid in selected:assert_moved(all_elements(copied)[eid],all_elements(moved)[eid],eid,17,11,box)
    assert moved['slides'][1:]==copied['slides'][1:]
    object_selection(page,selected);page.keyboard.press('Delete')
    expect(page.locator('.dm-workspace-slide .dm-workspace-el--selected')).to_have_count(0)
    expected=copy.deepcopy(moved)
    expected['slides'][0]['elements']=[e for e in expected['slides'][0]['elements'] if e['elementId'] not in selected]
    deleted=save(page,pid)
    same_content(deleted,expected)
    page.keyboard.press('Control+z');same_content(save(page,pid),moved)
    page.keyboard.press('Control+y');same_content(save(page,pid),deleted)
    page.reload();page.wait_for_selector('.dm-workspace-slide')
    same_content(save(page,pid),deleted)
    assert page.get_by_role('button',name='Mode sombre',exact=True).get_attribute('aria-pressed')=='true'
