"""Batch 10A : vrai Workspace, sources factices, dépendances, Undo/Redo, sauvegarde/F5."""
import json,math,os,statistics
from decimal import Decimal
from pathlib import Path
import pytest
from playwright.sync_api import expect
from test_p6_batch05_source import trame,associate,begin  # noqa: F401
from test_p5_batch3_clipboard import app,save  # noqa: F401
from test_p6_batch02_fx import cell,fx
from test_p6_batch03_return_trial import project
from test_calc_mode import calc

def enter(page,r,c,value,fraction=False):
    cell(page,r,c).click();fx(page).fill(value)
    fx(page).press('Enter')
    if fraction:
        cell(page,r,c).click()
        page.locator('.dm-workspace-ribbon').get_by_role('tab',name='Accueil',exact=True).click()
        percent=page.locator('.dm-workspace-ribbon').get_by_role('button',name='Format pourcentage',exact=True)
        if percent.get_attribute('aria-pressed')!='true':percent.click()

def value(p,r,c):return p['slides'][0]['elements'][0]['content']['rows'][r-1]['cells']['c'+str(c)]

def evidence(page,name,p):
    folder=os.environ.get('TRAME_B10A_AUDIT_DIR')
    if folder:
        out=Path(folder)/'workspace';out.mkdir(parents=True,exist_ok=True)
        (out/(name+'.json')).write_text(json.dumps(p,ensure_ascii=False,indent=2),encoding='utf-8')
        page.locator('.dm-workspace-slide').screenshot(path=str(out/(name+'.png')))

CASES=[
    ('PERF_ANNUALISEE',[100,110,365],'=PERF_ANNUALISEE(A2;$A$1;A3)',2,121,.1,.21),
    ('VOLATILITE',[.1,.2,.3],'=VOLATILITE($A$1:A$3;B1)',2,.4,statistics.stdev([.1,.2,.3])*math.sqrt(260),statistics.stdev([.1,.4,.3])*math.sqrt(260)),
    ('MAX_DRAWDOWN',[100,120,90],'=MAX_DRAWDOWN(A1:A3)',3,60,-.25,-.5),
    ('PERF_CUMULEE',[.1,-.1,.05],'=PERF_CUMULEE(A1:A3)',3,.2,math.prod([1.1,.9,1.05])-1,math.prod([1.1,.9,1.2])-1),
]

@pytest.mark.parametrize('name,xs,expression,changed_row,replacement,initial,after',CASES,ids=[c[0] for c in CASES])
def test_numeric_function_saved_recalculated_history_and_f5(app,name,xs,expression,changed_row,replacement,initial,after):
    rows=[[x,260 if i==0 else None,None,None,None] for i,x in enumerate(xs)]+[[None]*5,[None]*5]
    merges=[{'rowKey':'r4','columnKey':'c1','rowSpan':1,'colSpan':2}]
    page,pid=app([{'rows':5,'cols':5,'values':rows,'merges':merges,'layout':{'x':.05,'y':.1,'width':.85,'height':.5,'rotation':0}}]);calc(page,True)
    # L'assistance des fonctions existe mais reste masquée dans le design compact ; saisie réelle dans FX.
    assert page.locator('.dm-fx__help select option[value="'+name+'"]').count()==1
    enter(page,1,4,expression,fraction=True);enter(page,2,4,'=D1*2')
    before=save(page,pid)
    assert math.isclose(value(before,1,4)['value'],initial,rel_tol=1e-13,abs_tol=1e-15)
    assert value(before,2,4)['value']==value(before,1,4)['value']*2
    evidence(page,name+'-initial',before)
    enter(page,changed_row,1,str(replacement).replace('.',','));saved=save(page,pid)
    assert math.isclose(value(saved,1,4)['value'],after,rel_tol=1e-13,abs_tol=1e-15)
    assert value(saved,2,4)['value']==2*value(saved,1,4)['value']
    assert saved['slides'][0]['elements'][0]['content']['merges']==merges
    page.locator('[data-ref=btnUndo]').click();undo=save(page,pid)
    assert undo['slides']==before['slides']
    page.locator('[data-ref=btnRedo]').click();redo=save(page,pid);assert redo['slides']==saved['slides']
    page.reload();page.wait_for_selector('.dm-workspace-slide');cell(page,1,4).click()
    expect(fx(page)).to_have_value(expression)
    assert project(page,pid)['slides']==redo['slides']
    evidence(page,name+'-f5',project(page,pid))
    if name=='PERF_ANNUALISEE':
        enter(page,3,1,'30');save(page,pid);cell(page,1,4).click()
        expect(page.locator('.dm-fx__message')).to_contain_text('extrapolation')
        expect(page.locator('.dm-fx__message')).to_be_visible()

def alias_source(app):
    page,pid=app([{'rows':3,'cols':3,'values':[[None,None,None],[100,110,None],[None,None,None]],
        'layout':{'x':.03,'y':.1,'width':.75,'height':.4,'rotation':0}}]);calc(page,True)
    enter(page,1,1,'=PERF_YTD()');expect(cell(page,1,1)).to_have_text('#SOURCE!')
    associate(page);enter(page,1,2,'=A1*2')
    return page,pid

def test_ytd_source_two_bounds_preview_saved_f5_and_no_network(app):
    page,pid=alias_source(app);saved=save(page,pid);e=saved['slides'][0]['elements'][0]
    source=next(b for b in e['bindings'] if b['role']=='series');p=source['performance']
    assert p['period']=='YTD' and p['start']['requested']=='2025-12-31' and p['end']['requested']=='2026-08-31'
    assert p['start']['observed']<=p['start']['requested'] and p['end']['observed']<=p['end']['requested']
    expected=Decimal(str(p['end']['value']))/Decimal(str(p['start']['value']))-1
    assert abs(Decimal(str(value(saved,1,1)['value']))-expected)<Decimal('1e-13')
    assert value(saved,1,1)['formula']['expr']=='=PERF_YTD()' and value(saved,1,1)['formula']['sourceBindingId']==source['bindingId']
    assert value(saved,1,2)['value']==2*value(saved,1,1)['value']
    reads=[];page.on('request',lambda r:reads.append(r.url) if '/api/donnees/points' in r.url else None)
    page.reload();page.wait_for_selector('.dm-workspace-slide');cell(page,1,1).click()
    expect(fx(page)).to_have_value('=PERF_YTD()')
    page.locator('.dm-fx__calculate').dispatch_event('click');expect(page.locator('.dm-fx__message')).to_contain_text('Aperçu :')
    assert not reads and project(page,pid)['slides']==saved['slides']
    evidence(page,'PERF_YTD-f5',saved)

def test_ytd_reporting_refresh_history_and_explicit_other_period(app):
    page,pid=alias_source(app);before=save(page,pid)
    begin(page);page.locator('[data-act=dates]').click()
    page.locator('[data-input=return-report]').fill('2026-07-31');page.locator('[data-input=return-report]').press('Tab')
    expect(page.locator('[data-return-value]')).to_be_visible(timeout=30000)
    page.locator('[data-act=apply]').click()
    updated=save(page,pid)
    # P10-26 (D2) : la date de reporting n'est plus modifiée ; la date de fin choisie (31/07) est enregistrée comme date FIXE de la source
    assert next(b for b in updated['slides'][0]['elements'][0]['bindings'] if b['role']=='series')['dateRule']=={'kind':'fixed','date':'2026-07-31'} and value(updated,1,1)['formula']['expr']=='=PERF_YTD()'
    assert value(updated,1,1)['value']!=value(before,1,1)['value'] and value(updated,1,2)['value']==2*value(updated,1,1)['value']
    page.locator('[data-ref=btnUndo]').click();assert save(page,pid)['slides']==before['slides']
    page.locator('[data-ref=btnRedo]').click();assert save(page,pid)['slides']==updated['slides']
    begin(page);page.locator('[data-act=dates]').click();page.locator('[data-input=return-period]').select_option('1M')
    expect(page.locator('[data-return-value]')).to_be_visible(timeout=30000)
    expect(page.locator('[data-act=apply]')).to_be_enabled();page.locator('[data-act=apply]').click()
    changed=save(page,pid);assert value(changed,1,1)['formula']['expr']=='=PERF_SOURCE("1M")'
    assert changed['slides'][0]['elements'][0]['bindings'][0]['performance']['period']=='1M'
    page.reload();page.wait_for_selector('.dm-workspace-slide');assert project(page,pid)['slides']==changed['slides']
    evidence(page,'PERF_YTD-explicit-period-change',changed)

def test_legacy_points_are_never_silently_converted(app):
    page,pid=app([{'rows':3,'cols':4,'values':[[4.35,None,None,None],[.05,None,None,None],[.03,None,None,None]],
        'style':{'cellStyles':{'r1':{'c1':{'format':{'kind':'percent','decimals':2,'currency':None}}}}},
        'layout':{'x':.03,'y':.1,'width':.8,'height':.35,'rotation':0}}]);old=project(page,pid)
    writes=[];page.on('request',lambda r:writes.append(r.url) if r.method=='PUT' else None)
    page.reload();page.wait_for_selector('.dm-workspace-slide');assert project(page,pid)['slides']==old['slides'] and not writes
    calc(page,True);cell(page,1,4).click();fx(page).fill('=PERF_CUMULEE(A1:A3)')
    page.locator('.dm-fx__calculate').dispatch_event('click');expect(page.locator('.dm-fx__message')).to_contain_text('points')
    fx(page).press('Enter');expect(cell(page,1,4)).to_have_text('#VALEUR!')
    saved=save(page,pid);assert value(saved,1,1)['value']==4.35 and value(saved,1,4)['value'] is None
    enter(page,1,3,'=A1/100',fraction=True);enter(page,2,3,'0,05');enter(page,3,3,'0,03')
    enter(page,1,4,'=PERF_CUMULEE(C1:C3)',fraction=True);converted=save(page,pid)
    expected=(1+.0435)*(1+.05)*(1+.03)-1
    assert math.isclose(value(converted,1,4)['value'],expected,rel_tol=1e-13) and value(converted,1,1)['value']==4.35
    page.reload();page.wait_for_selector('.dm-workspace-slide');assert project(page,pid)['slides']==converted['slides']
    evidence(page,'legacy-points-explicit-conversion-f5',converted)

def test_function_name_in_plain_text_does_not_trigger_financial_notice(app):
    page,pid=app([{'rows':2,'cols':2,'values':[[None,None],[None,None]]}])
    literal='PERF_ANNUALISEE(110;100;30)'
    cell(page,1,1).click();fx(page).fill(literal)
    expect(page.locator('.dm-fx__message')).not_to_contain_text('extrapolation')
    fx(page).press('Enter');saved=save(page,pid)
    assert value(saved,1,1)=={'value':literal,'bindingId':None}
    page.reload();page.wait_for_selector('.dm-workspace-slide');cell(page,1,1).click()
    expect(page.locator('.dm-fx__message')).not_to_contain_text('extrapolation')
    assert project(page,pid)['slides']==saved['slides']
    evidence(page,'ordinary-function-name-text-f5',saved)
