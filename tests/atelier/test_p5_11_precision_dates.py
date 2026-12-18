"""P5-11: precision and dates, real ribbon and persisted source values."""
import copy
from test_p5_batch4_formats import app,clipboard_app,trame,choose,button,percent,kind  # noqa: F401
from test_p5_batch3_clipboard import cell,save,tables


def test_p511_format_change_keeps_source_strings_and_dates(app):
    original=[['1234,567891','30/09/2026','01/02/03'],['2026-09-30','2026-02-29',0],['00123',None,'']]
    page,pid=app([{'rows':3,'cols':3,'values':original}])
    before=tables(save(page,pid))[0]
    for row,col,newkind in [('r1','c1','number'),('r1','c2','date'),('r1','c3','date'),('r2','c1','date'),('r2','c2','date'),('r2','c3','date')]:
        choose(page,row,col);kind(page,newkind)
    after=tables(save(page,pid))[0]
    assert after['content']==before['content']
    assert after['bindings']==before['bindings']


def test_p511_b_precision_mixed_formats_limits_and_reload(app):
    num={'kind':'number','decimals':2,'currency':None}
    money={'kind':'currency','decimals':3,'currency':'USD'}
    pct={'kind':'percent','decimals':3,'currency':None}
    dt={'kind':'date','decimals':0,'currency':None}
    style={'cellStyles':{'r1':{'c1':{'format':num,'bold':True,'background':'#FFFF00'},'c2':{'format':money}},
                         'r2':{'c1':{'format':pct},'c2':{'format':dt}}}}
    values=[[0,9876.543219,'00123'],[-12.345678,'2026-09-30',None],[0,'','note']]
    page,pid=app([{'rows':3,'cols':3,'values':values,'style':style}])
    choose(page)
    cell(page,'t0','r1','c1').dblclick()
    page.keyboard.press('Control+a');page.keyboard.insert_text('1234,567891');page.keyboard.press('Escape')
    before=tables(save(page,pid))[0]
    assert before['content']['rows'][0]['cells']['c1']['value']==1234.567891
    choose(page)
    assert cell(page,'t0','r1','c1').inner_text()=='1\u202f234,57'
    for _ in range(2):button(page,'Ajouter une décimale').click()
    assert cell(page,'t0','r1','c1').inner_text()=='1\u202f234,5679'
    four=tables(save(page,pid))[0]
    assert four['content']==before['content'] and four['bindings']==before['bindings']
    choose(page)
    for _ in range(2):button(page,'Réduire les décimales').click()
    assert tables(save(page,pid))[0]==before
    choose(page)
    for r,c in [('r1','c2'),('r2','c1'),('r2','c2'),('r1','c3')]:cell(page,'t0',r,c).click(modifiers=['Control'])
    button(page,'Ajouter une décimale').click()
    mixed=tables(save(page,pid))[0]
    expected=copy.deepcopy(before)
    for r,c in [('r1','c1'),('r1','c2'),('r2','c1')]:expected['style']['cellStyles'][r][c]['format']['decimals']+=1
    assert mixed==expected
    page.locator('[data-ref=btnUndo]').click()
    assert tables(save(page,pid))[0]==before
    page.locator('[data-ref=btnRedo]').click()
    assert tables(save(page,pid))[0]==mixed
    page.reload();page.wait_for_selector('[data-dm-element-id=t0]')
    assert tables(save(page,pid))[0]==mixed
    choose(page)
    for _ in range(3):button(page,'Réduire les décimales').click()
    assert button(page,'Réduire les décimales').is_disabled()
    for _ in range(6):button(page,'Ajouter une décimale').click()
    assert button(page,'Ajouter une décimale').is_disabled()
    assert tables(save(page,pid))[0]['content']==before['content']


def test_p511_d_dates_calendar_ambiguity_timezones_history_f5(app):
    values=[['2026-03-29','30/09/2026','01/02/03'],['2026-10-25T23:30:00Z','2026-02-29','0000-01-01'],[45000,'2024-02-29',None]]
    page,pid=app([{'rows':3,'cols':3,'values':values},{'rows':1,'cols':1,'slide':1}])
    before=tables(save(page,pid))[0]
    choose(page);page.keyboard.press('Control+a');kind(page,'date')
    expected=[['29/03/2026','30/09/2026','01/02/03'],['26/10/2026','2026-02-29','0000-01-01'],['45000','29/02/2024','Non renseigné']]
    session=page.context.new_cdp_session(page)
    for zone in ('Pacific/Auckland','America/Los_Angeles'):
        session.send('Emulation.setTimezoneOverride',{'timezoneId':zone})
        # Force actual rendering in the emulated zone, without a data/history action.
        page.locator('.dm-workspace-thumbs [data-dm-slide-id]').nth(1).click()
        page.locator('.dm-workspace-thumbs [data-dm-slide-id]').nth(0).click()
        rendered=page.locator('.dm-workspace-slide [data-dm-element-id=t0] tbody tr').evaluate_all('rs=>rs.map(r=>[...r.cells].map(c=>c.textContent))')
        assert rendered==expected
    assert 'Date non valide' not in (cell(page,'t0','r1','c2').get_attribute('title') or '')
    assert 'Date non valide' in cell(page,'t0','r1','c3').get_attribute('title')
    after=tables(save(page,pid))[0]
    assert after['content']==before['content'] and after['bindings']==before['bindings']
    page.locator('[data-ref=btnUndo]').click()
    assert tables(save(page,pid))[0]==before
    page.locator('[data-ref=btnRedo]').click()
    assert tables(save(page,pid))[0]==after


    page.reload();page.wait_for_selector('[data-dm-element-id=t0]')
    assert tables(save(page,pid))[0]==after


def test_batch4_cohabitation_binding_sidebar_percent_decimals_copy_f5(app):
    from test_phase5_sidebar_donnees import ouvrir_sidebar_clic_droit,sidebar,cellule
    from test_p5_batch3_clipboard import copy_range,paste_current
    money={'kind':'currency','decimals':4,'currency':'USD'}
    num={'kind':'number','decimals':2,'currency':None}
    style={'cellStyles':{'r1':{'c1':{'format':num,'bold':True,'background':'#FFFF00'},'c2':{'format':money}}}}
    page,pid=app([{'rows':2,'cols':3,'values':[[12.3456789,0,'2026-09-30'],['00123',None,'']],'style':style,'link':True},{'rows':2,'cols':3}])
    before=tables(save(page,pid))
    choose(page);percent(page).click()
    for _ in range(2):button(page,'Ajouter une décimale').click()
    assert cell(page,'t0','r1','c1').inner_text()=='12,3457\u202f%'
    percent(page).click()
    assert tables(save(page,pid))==before
    choose(page,'r1','c2');percent(page).click();button(page,'Ajouter une décimale').click()
    assert cell(page,'t0','r1','c2').inner_text()=='108,31000\u202f%'
    on=tables(save(page,pid))
    assert on[0]['content']==before[0]['content'] and on[0]['bindings']==before[0]['bindings']
    ouvrir_sidebar_clic_droit(page,'t0');cellule(page,'L1C2').click()
    assert '108.31' in sidebar(page).locator('.dm-tdp-kv').inner_text()
    copy_range(page,'t0','r1','c2','r1','c2')
    cell(page,'t1','r2','c2').click();paste_current(page)
    copied=tables(save(page,pid))
    assert copied[0]==on[0]
    choose(page,'r2','c2','t1');percent(page).click()
    restored=tables(save(page,pid))
    assert restored[1]['style']['cellStyles']['r2']['c2']['format']==money
    assert restored[1]['content']==copied[1]['content'] and restored[1]['bindings']==copied[1]['bindings']
    page.locator('[data-ref=btnUndo]').click()
    assert tables(save(page,pid))==copied
    page.locator('[data-ref=btnRedo]').click()
    assert tables(save(page,pid))==restored
    page.reload();page.wait_for_selector('[data-dm-element-id=t0]')
    assert tables(save(page,pid))==restored
    choose(page,'r1','c2');percent(page).click()
    final=tables(save(page,pid))
    assert final[0]==before[0] and final[1]==restored[1]
