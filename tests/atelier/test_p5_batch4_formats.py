"""Batch 4: real TRAME, synthetic storage, ribbon actions and persisted raw data."""
import copy
import pytest
from test_phase5_sidebar_donnees import trame  # noqa: F401
from test_p5_batch3_clipboard import app as clipboard_app,cell,save,tables,copy_range,paste_current  # noqa: F401


@pytest.fixture
def app(clipboard_app):
    def start(*args):
        page,pid=clipboard_app(*args)
        page.add_init_script("""window.__copyEvents=[];window.__pasteEvents=[];
          window.addEventListener('copy',e=>__copyEvents.push({trusted:e.isTrusted,html:e.clipboardData.getData('text/html')}));
          document.addEventListener('paste',e=>__pasteEvents.push({trusted:e.isTrusted,types:[...e.clipboardData.types]}),true);""")
        return page,pid
    return start


def choose(page,row='r1',col='c1',eid='t0'):
    cell(page,eid,row,col).click()
    page.locator('.dm-workspace-ribbon').get_by_role('tab',name='Accueil',exact=True).click()


def button(page,name):
    return page.locator('.dm-workspace-ribbon').get_by_role('button',name=name,exact=True)


def percent(page):return button(page,'Format pourcentage')


def kind(page,value):
    page.locator('.dm-workspace-ribbon select[aria-label="Format de nombre"]').select_option(value)


def test_p510_a_on_off_exact_format_raw_history_reload(app):
    page,pid=app([{'rows':3,'cols':3,'values':[['','',''],['','',''],['','','']]}])
    choose(page)
    kind(page,'number')
    cell(page,'t0','r1','c1').dblclick()
    page.keyboard.press('Control+a');page.keyboard.insert_text('12,345678');page.keyboard.press('Escape')
    before=tables(save(page,pid))[0]
    assert before['content']['rows'][0]['cells']['c1']['value']==12.345678
    choose(page)
    percent(page).click()
    assert percent(page).get_attribute('aria-pressed')=='true'
    assert cell(page,'t0','r1','c1').inner_text()=='12,35\u202f%'
    on=tables(save(page,pid))[0]
    assert on['content']==before['content'] and on['bindings']==before['bindings']
    page.locator('[data-ref=btnUndo]').click()
    assert tables(save(page,pid))[0]==before
    page.locator('[data-ref=btnRedo]').click()
    assert tables(save(page,pid))[0]==on
    page.reload();page.wait_for_selector('[data-dm-element-id=t0]')
    choose(page)
    percent(page).click()
    assert percent(page).get_attribute('aria-pressed')=='false'
    assert cell(page,'t0','r1','c1').inner_text()=='12,35'
    assert tables(save(page,pid))[0]==before
    page.locator('[data-ref=btnUndo]').click()
    assert tables(save(page,pid))[0]==on
    page.locator('[data-ref=btnRedo]').click()
    assert tables(save(page,pid))[0]==before


def test_p510_c_mixed_disjoint_column_and_existing_percent(app):
    formats={'c1':{'kind':'currency','decimals':4,'currency':'USD'},'c2':{'kind':'number','decimals':3,'currency':None},'c3':{'kind':'text','decimals':0,'currency':None}}
    style={'columnStyles':{k:{'align':'left','widthRatio':None,'format':f} for k,f in formats.items()},
           'cellStyles':{'r1':{'c1':{'format':{'kind':'number','decimals':2,'currency':None},'bold':True,'background':'#FFFF00'}},
                         'r2':{'c2':{'format':{'kind':'percent','decimals':1,'currency':None}}},'r3':{'c3':{'format':None}}}}
    values=[[1234.567891,-12.345678,0],[12.345678,3.141592,'00123'],['2026-09-30',None,'']]
    page,pid=app([{'rows':3,'cols':3,'values':values,'style':style}])
    before=tables(save(page,pid))[0]
    # No prior format can be invented for legacy percentages.
    choose(page,'r2','c2');percent(page).click()
    assert page.locator('.dm-workspace-toast__msg').filter(has_text='Format précédent indisponible').count()>0
    assert page.locator('[data-ref=btnUndo]').is_disabled()
    assert tables(save(page,pid))[0]==before
    choose(page)
    for r,c in [('r1','c2'),('r2','c1'),('r2','c2'),('r3','c3')]:cell(page,'t0',r,c).click(modifiers=['Control'])
    assert percent(page).get_attribute('aria-pressed')=='mixed'
    percent(page).click()
    assert percent(page).get_attribute('aria-pressed')=='true'
    percent(page).click()
    assert percent(page).get_attribute('aria-pressed')=='mixed'
    assert tables(save(page,pid))[0]==before
    choose(page)
    cell(page,'t0','r3','c1').click(modifiers=['Shift'])
    percent(page).click();percent(page).click()
    assert tables(save(page,pid))[0]==before


def test_p510_ef_binding_and_copied_restore_metadata_reload(app):
    fmt={'kind':'currency','decimals':4,'currency':'USD'}
    page,pid=app([{'rows':2,'cols':3,'link':True,'style':{'cellStyles':{'r1':{'c2':{'format':fmt}}}}},{'rows':2,'cols':3}])
    before=tables(save(page,pid))
    choose(page,'r1','c2');percent(page).click()
    on=tables(save(page,pid))
    assert on[0]['content']==before[0]['content'] and on[0]['bindings']==before[0]['bindings']
    page.reload();page.wait_for_selector('[data-dm-element-id=t0]')
    copy_range(page,'t0','r1','c2','r1','c2')
    cell(page,'t1','r2','c2').click();paste_current(page)
    copied=tables(save(page,pid))
    assert copied[0]==on[0]
    page.reload();page.wait_for_selector('[data-dm-element-id=t1]')
    choose(page,'r2','c2','t1');percent(page).click()
    result=tables(save(page,pid))
    assert result[0]==on[0]
    own=result[1]['style']['cellStyles']['r2']['c2']
    assert own['format']==fmt and 'percentRestore' not in own
    assert result[1]['content']==copied[1]['content'] and result[1]['bindings']==copied[1]['bindings']


def test_p510_dropdown_percent_restores_without_converting_strings(app):
    page,pid=app([{'rows':2,'cols':2,'values':[['12,345678',0],[None,'']]}])
    before=tables(save(page,pid))[0]
    choose(page);kind(page,'percent')
    on=tables(save(page,pid))[0]
    assert on['content']==before['content']
    choose(page);percent(page).click()
    assert tables(save(page,pid))[0]==before


def test_p510_restore_metadata_validation_parity(app):
    from trame import projets
    page,pid=app([{'rows':2,'cols':2}])
    before=save(page,pid)
    fmt={'kind':'number','decimals':3,'currency':None}
    cases=[({'format':fmt,'source':s},True) for s in ('cell','column','null')]
    cases += [({'source':'cell'},False),({'format':fmt,'source':'unknown'},False),
              ({'format':dict(fmt,decimals=7),'source':'cell'},False),({'format':fmt,'source':'cell','extra':1},False)]
    for metadata,valid in cases:
        p=copy.deepcopy(before)
        p['slides'][0]['elements'][0]['style']['cellStyles']={'r1':{'c1':{'percentRestore':metadata}}}
        assert (projets.erreurs(p)==[])==valid
        assert page.evaluate('p=>DeckMaker.utils.validateProject(p).ok',p)==valid
