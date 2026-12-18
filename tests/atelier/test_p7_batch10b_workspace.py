"""P7-10B : saisie FX visible, transactions, erreurs, sources inchangées et F5 réels."""
import json,math,os,statistics
from pathlib import Path
import pytest
from playwright.sync_api import expect
from test_p7_batch10a_workspace import trame,app,save,enter,value,project,cell,fx,calc  # noqa: F401

NAMES=['SHARPE','CORRELATION','COVARIANCE','BETA','MOYENNE_PONDEREE']

def expression(name):return '='+name+'($A$1:A$3;'+('C1;C2' if name=='SHARPE' else '$B$1:B$3')+')'

def expected(name,a,b):
    if name=='SHARPE':return statistics.mean(a)/statistics.stdev(a)*math.sqrt(12)
    if name=='CORRELATION':return statistics.correlation(a,b)
    if name=='COVARIANCE':return statistics.covariance(a,b)
    if name=='BETA':return statistics.covariance(a,b)/statistics.variance(b)
    return math.fsum(x*w for x,w in zip(a,b))

def evidence(page,name,p):
    folder=os.environ.get('TRAME_B10B_AUDIT_DIR')
    if folder:
        out=Path(folder)/'workspace';out.mkdir(parents=True,exist_ok=True)
        (out/(name+'.json')).write_text(json.dumps(p,ensure_ascii=False,indent=2),encoding='utf-8')
        page.locator('.dm-workspace-slide').screenshot(path=str(out/(name+'.png')))

def differences(a,b,path=''):
    if isinstance(a,dict) and isinstance(b,dict):
        return [d for k in a.keys()|b.keys() for d in differences(a.get(k),b.get(k),path+'/'+str(k))]
    if isinstance(a,list) and isinstance(b,list) and len(a)==len(b):
        return [d for i,(x,y) in enumerate(zip(a,b)) for d in differences(x,y,path+'/'+str(i))]
    return [] if a==b else [(path,a,b)]

@pytest.mark.parametrize('name',NAMES)
def test_fx_recalculate_history_errors_save_f5(app,name):
    a=[.01,.02,.04];b=[.2,.3,.5];rows=[[a[i],b[i],[0,12,None][i],None,None] for i in range(3)]+[[None]*5]
    merges=[{'rowKey':'r4','columnKey':'c1','rowSpan':1,'colSpan':2}]
    page,pid=app([{'rows':4,'cols':5,'values':rows,'merges':merges,
        'style':{'cellStyles':{'r2':{'c1':{'format':{'kind':'number','decimals':2,'currency':None}}}}},
        'layout':{'x':.04,'y':.12,'width':.88,'height':.4,'rotation':0}}]);old=project(page,pid)
    writes=[];page.on('request',lambda r:writes.append(r.url) if r.method=='PUT' else None)
    page.reload();page.wait_for_selector('.dm-workspace-slide');assert not writes and project(page,pid)['slides']==old['slides']
    calc(page,True);assert page.locator('.dm-fx__help select option[value="'+name+'"]').count()==1
    enter(page,1,4,expression(name));enter(page,2,4,'=D1*2');before=save(page,pid)
    assert math.isclose(value(before,1,4)['value'],expected(name,a,b),rel_tol=3e-14,abs_tol=1e-17)
    assert value(before,2,4)['value']==2*value(before,1,4)['value']
    evidence(page,name+'-initial',before)
    enter(page,2,1,'0,03');after=save(page,pid);a[1]=.03
    assert math.isclose(value(after,1,4)['value'],expected(name,a,b),rel_tol=3e-14,abs_tol=1e-17)
    assert value(after,1,4)['value']!=value(before,1,4)['value'] and value(after,2,4)['value']==2*value(after,1,4)['value']
    assert after['slides'][0]['elements'][0]['content']['merges']==merges
    for i in range(1,4):assert value(after,i,2)==value(old,i,2)  # Poids / benchmark bruts intacts.
    page.locator('[data-ref=btnUndo]').click();assert save(page,pid)['slides']==before['slides']
    page.locator('[data-ref=btnRedo]').click();assert save(page,pid)['slides']==after['slides']
    enter(page,2,1,'');expect(cell(page,1,4)).to_have_text('#DONNEE!');expect(cell(page,2,4)).to_have_text('#DONNEE!')
    bad=save(page,pid);assert value(bad,1,4)['value'] is None and value(bad,1,4)['formula']['error']=='#DONNEE!'
    evidence(page,name+'-error',bad)
    enter(page,2,1,'0,03');corrected=save(page,pid)
    evidence(page,name+'-corrected',corrected)
    assert not differences(corrected['slides'],after['slides']),differences(corrected['slides'],after['slides'])
    page.reload();page.wait_for_selector('.dm-workspace-slide');cell(page,1,4).click()
    expect(fx(page)).to_have_value(expression(name));assert project(page,pid)['slides']==corrected['slides']
    if name=='SHARPE':
        expect(page.locator('.dm-fx__message')).to_contain_text('moins de 30 observations')
        expect(page.locator('.dm-fx__message')).to_be_visible()
    evidence(page,name+'-f5',project(page,pid))

def test_five_functions_coexist_and_recalculate(app):
    page,pid=app([{'rows':5,'cols':5,'values':[[.01,.2,0,None,None],[.02,.3,12,None,None],[.04,.5,None,None,None],[None]*5,[None]*5]}]);calc(page,True)
    for i,name in enumerate(NAMES,1):enter(page,i,4,expression(name))
    enter(page,1,5,'=SOMME(D1:D5)');before=save(page,pid)
    assert math.isclose(value(before,1,5)['value'],sum(expected(n,[.01,.02,.04],[.2,.3,.5]) for n in NAMES),rel_tol=1e-14)
    enter(page,2,1,'0,03');after=save(page,pid)
    assert math.isclose(value(after,1,5)['value'],sum(expected(n,[.01,.03,.04],[.2,.3,.5]) for n in NAMES),rel_tol=1e-14)
    page.reload();page.wait_for_selector('.dm-workspace-slide');assert project(page,pid)['slides']==after['slides']
    evidence(page,'five-functions-f5',after)

def test_sharpe_notice_threshold_plain_text_and_quoted_text(app):
    page,pid=app([{'rows':30,'cols':4,'values':[[.01+i*.001,None,None,None] for i in range(30)]}]);calc(page,True)
    enter(page,1,4,'=SHARPE(A1:A30;0;260)');save(page,pid);cell(page,1,4).click()
    expect(page.locator('.dm-fx__message')).not_to_contain_text('moins de 30')
    enter(page,1,4,'=SHARPE(A1:A29;0;260)');save(page,pid);cell(page,1,4).click()
    expect(page.locator('.dm-fx__message')).to_contain_text('moins de 30')
    enter(page,2,4,'SHARPE(A1:A2;0;260)');cell(page,2,4).click()
    expect(page.locator('.dm-fx__message')).not_to_contain_text('moins de 30')
    enter(page,3,4,'=SI(VRAI;"SHARPE(A1:A2;0;260)";0)');save(page,pid);cell(page,3,4).click()
    expect(page.locator('.dm-fx__message')).not_to_contain_text('moins de 30')
    evidence(page,'sharpe-notice-threshold',project(page,pid))
