"""Vrai Workspace : FX, F5 IndexedDB synthétique, commandes, transactions et 409."""
import json,math,re,os
from pathlib import Path
from decimal import Decimal
import pytest
from playwright.sync_api import expect
from test_p7_batch10a_workspace import trame,app,save,enter,value,project,cell,fx,calc  # noqa: F401
from test_p6_batch05_source import setup_source


def command(page,label):
    page.locator('[data-ref=btnRecalculate]').click()
    page.get_by_role('menuitem',name=label,exact=True).click()


def status(page,kind):
    expect(page.locator('[data-ref=calculationStatus]')).to_have_attribute('data-state',kind)


def evidence(page,name,p):
    if not os.environ.get('TRAME_P71213_AUDIT'):return
    folder=Path(os.environ['TRAME_P71213_AUDIT'])/'workspace';folder.mkdir(parents=True,exist_ok=True)
    (folder/(name+'.json')).write_text(json.dumps(p,ensure_ascii=False,indent=2),encoding='utf8')
    page.locator('.dm-workspace-slide').screenshot(path=str(folder/(name+'.png')))


def test_real_fx_incremental_f5_cache_fraction_points_and_commands(app):
    page,pid=app([{'rows':2,'cols':5,'values':[[100,None,None,None,4.35],[None]*5],
        'style':{'showHeader':False,'cellStyles':{'r1':{'c5':{'format':{'kind':'percent','decimals':2,'currency':None}}}}}}])
    page.add_init_script('window.TRAME_SYNTHETIC_CACHE='+json.dumps({'synthetic':True,'context':'synthetic:workspace','projectIds':[pid]}))
    page.reload();cell(page,1,1).click()
    enter(page,1,2,'=A1+1');enter(page,1,3,'=B1*2');enter(page,1,4,'=PERF(105;100)',fraction=True)
    first=save(page,pid)
    evidence(page,'incremental-before',first)
    assert math.isclose(value(first,1,4)['value'],.05,rel_tol=0,abs_tol=8*math.ulp(.05))
    expect(cell(page,1,4)).to_have_text(re.compile(r'5,0\s%'))
    assert first['slides'][0]['elements'][0]['style']['cellStyles']['r1']['c4']['format']['percentBasis']=='fraction'
    expect(cell(page,1,5)).to_contain_text('4,35')
    enter(page,1,1,'105');after=save(page,pid)
    assert value(after,1,3)['value']==212 and value(after,1,4)==value(first,1,4)
    evidence(page,'incremental-after',after)
    assert page.evaluate('DeckMaker.calculationModel.last.evaluated')==['B1','C1']
    assert page.evaluate('DeckMaker.calculationModel.last.reused')==['D1']
    reads=[];page.on('request',lambda r:reads.append(r.url) if '/donnees/points' in r.url else None)
    # P7-12 (SEC-02) : les résultats, déjà enregistrés avec le projet, ne sont PAS dupliqués dans IndexedDB.
    assert page.evaluate("""async()=>{const db=await new Promise(r=>{const q=indexedDB.open('trame-calculation-'+DeckMaker.calculationCache.version+'-synthetic:workspace');q.onsuccess=()=>r(q.result)});
      const all=await new Promise(r=>{const q=db.transaction('results').objectStore('results').getAll();q.onsuccess=()=>r(q.result)});db.close();
      return all.length}""")==0
    page.reload();cell(page,1,3).click()
    # Après F5, les valeurs viennent du projet ; les formules sont réévaluées en mémoire, sans lecture DataLoader.
    assert set(page.evaluate('DeckMaker.calculationModel.last.evaluated'))=={'B1','C1','D1'}
    assert not reads and project(page,pid)['slides']==after['slides']
    evidence(page,'incremental-f5',project(page,pid))
    command(page,'Recalculer tout');status(page,'snapshot')
    assert set(page.evaluate('DeckMaker.calculationModel.last.evaluated'))=={'B1','C1','D1'} and not reads
    assert save(page,pid)['slides']==after['slides']
    # F5 démarre un nouvel historique ; effectuer ensuite une modification réversible.
    enter(page,1,1,'110');changed=save(page,pid)
    page.locator('[data-ref=btnUndo]').click();assert save(page,pid)['slides']==after['slides']
    page.locator('[data-ref=btnRedo]').click();assert save(page,pid)['slides']==changed['slides']
    command(page,'Vider le cache');status(page,'snapshot')


@pytest.mark.parametrize('period',['1M','3M','6M','YTD','1A'])
def test_refresh_source_uses_two_bounds_and_local_never_reads(app,period):
    page,pid=setup_source(app,period);enter(page,1,2,'=A1*2');before=save(page,pid)
    reads=[];page.on('request',lambda r:reads.append(r.url) if '/donnees/points' in r.url else None)
    command(page,'Recalculer tout');status(page,'snapshot');assert not reads
    command(page,'Actualiser les données + recalculer');status(page,'fresh');assert len(reads)==1
    after=save(page,pid);c=value(after,1,1);p=after['slides'][0]['elements'][0]['bindings'][0]['performance']
    assert abs(Decimal(str(c['value']))-(Decimal(str(p['end']['value']))/Decimal(str(p['start']['value']))-1))<Decimal('1e-13')
    assert value(after,1,2)['value']==2*c['value'] and p['period']==period
    assert all(p[k]['observed']<=p[k]['requested'] for k in ['start','end'])
    assert after['slides']==before['slides']


@pytest.mark.parametrize('fault',['failure','stale','late','cancel'])
def test_failed_cancelled_late_refresh_preserves_source_and_formula(app,fault):
    page,pid=setup_source(app);enter(page,1,2,'=A1*2');before=save(page,pid)
    pending=[]
    def intercept(route):
        if fault=='failure':route.fulfill(status=503,json={'detail':'Synthetic failure'})
        elif fault=='stale':route.fulfill(json={'points':[{'date':'2020-01-01','value':999}]})
        else:pending.append(route)
    page.route('**/api/donnees/points?**',intercept)
    command(page,'Actualiser les données + recalculer')
    if fault in ['late','cancel']:
        status(page,'running')
        if fault=='cancel':command(page,'Annuler l’actualisation');status(page,'cancelled')
        else:enter(page,2,2,'123');status(page,'snapshot')
        page.wait_for_timeout(100)
        assert pending
        for route in pending:route.fulfill(json={'points':[{'date':'2026-07-31','value':100},{'date':'2026-08-31','value':150}]})
        page.wait_for_timeout(100)
    else:status(page,'failure')
    after=save(page,pid)
    assert value(after,1,1)==value(before,1,1) and value(after,1,2)==value(before,1,2)
    assert after['slides'][0]['elements'][0]['bindings']==before['slides'][0]['elements'][0]['bindings']
    if fault=='late':assert value(after,2,2)['value']==123
    assert page.locator('[data-ref=calculationStatus]').get_attribute('data-state')!='fresh'


def test_refresh_changes_atomic_history_and_409_keeps_local_state(app):
    page,pid=setup_source(app);enter(page,1,2,'=A1*2');before=save(page,pid)
    page.route('**/api/donnees/points?**',lambda r:r.fulfill(json={'points':[{'date':'2026-07-31','value':100},{'date':'2026-08-31','value':105}]}))
    command(page,'Actualiser les données + recalculer');status(page,'fresh');after=save(page,pid)
    evidence(page,'remote-validated',after)
    assert math.isclose(value(after,1,1)['value'],.05,rel_tol=0,abs_tol=8*math.ulp(.05))
    assert value(after,1,2)['value']==2*value(after,1,1)['value']
    page.locator('[data-ref=btnUndo]').click();assert save(page,pid)['slides']==before['slides']
    page.locator('[data-ref=btnRedo]').click();assert save(page,pid)['slides']==after['slides']
    page.reload();cell(page,1,1).click();assert project(page,pid)['slides']==after['slides']
    # Révision concurrente réelle ; le serveur doit refuser la sauvegarde périmée avec 409.
    page.evaluate("""async id=>{const p=await(await fetch('api/projets/'+id)).json();p.name+=' concurrent';
      const r=await fetch('api/projets/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,auteur:'Concurrent',base:p.trame.revision,
        calculationContract:'trame-calc-1',formulaSourceContract:'trame-source-1'})});if(!r.ok)throw Error(await r.text())}""",pid)
    enter(page,2,2,'321')
    with page.expect_response(lambda r:r.request.method=='PUT' and '/api/projets/' in r.url) as response:page.keyboard.press('Control+s')
    assert response.value.status==409
    expect(cell(page,2,2)).to_have_text(re.compile(r'321(?:,0+)?'))
    assert value(project(page,pid),2,2)['value']!=321


def test_refresh_derived_error_refuses_entire_transaction(app):
    page,pid=app([{'rows':2,'cols':3,'values':[[None,108.31,None],[None]*3],'link':True}])
    enter(page,1,3,'=1/B1');before=save(page,pid)
    page.route('**/api/donnees/points?**',lambda r:r.fulfill(json={'points':[{'date':'2026-08-31','value':0}]}))
    command(page,'Actualiser les données + recalculer');status(page,'failure')
    assert save(page,pid)['slides']==before['slides']
