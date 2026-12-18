"""Clôture : cache muet et deux vraies actualisations HTTP simultanées."""
import json,math,re
from playwright.sync_api import expect
from test_p7_cache_recalculation_workspace import trame,app,save,enter,value,project,cell,command,status,evidence  # noqa: F401
from test_p6_batch05_source import setup_source


def test_workspace_still_opens_saves_and_reloads_when_indexeddb_stalls(app):
    page,pid=app([{'rows':2,'cols':3,'values':[[100,None,None],[None]*3]}])
    page.add_init_script('window.TRAME_SYNTHETIC_CACHE='+json.dumps({'synthetic':True,'context':'synthetic:stalled-workspace','projectIds':[pid]})+";const originalOpen=IDBFactory.prototype.open;IDBFactory.prototype.open=function(name){return name.includes('stalled-workspace')?{}:originalOpen.apply(this,arguments)}")
    page.reload();page.wait_for_selector('.dm-workspace-slide',timeout=10000)
    enter(page,1,2,'=PERF(105;100)');enter(page,1,3,'=B1*2');before=save(page,pid)
    assert math.isclose(value(before,1,2)['value'],.05,rel_tol=0,abs_tol=8*math.ulp(.05))
    assert value(before,1,3)['value']==2*value(before,1,2)['value']
    expect(page.locator('[data-ref=calculationStatus]')).to_have_attribute('title',re.compile('unavailable'))
    page.reload();cell(page,1,2).click()
    assert save(page,pid)['slides']==before['slides']
    evidence(page,'cache-stalled-fallback',before)


def test_two_remote_refreshes_old_response_after_newer_success(app):
    page,pid=setup_source(app);enter(page,1,2,'=A1*2');before=save(page,pid);pending=[]
    page.route('**/api/donnees/points?**',lambda route:pending.append(route))
    command(page,'Actualiser les données + recalculer');status(page,'running')
    command(page,'Actualiser les données + recalculer');status(page,'running')
    page.wait_for_timeout(100);assert len(pending)==2
    pending[1].fulfill(json={'points':[{'date':'2026-07-31','value':100},{'date':'2026-08-31','value':105}]})
    status(page,'fresh');newer=save(page,pid)
    pending[0].fulfill(json={'points':[{'date':'2026-07-31','value':100},{'date':'2026-08-31','value':150}]})
    page.wait_for_timeout(100);after=save(page,pid)
    assert after['slides']==newer['slides'] and after['slides']!=before['slides']
    assert math.isclose(value(after,1,1)['value'],.05,rel_tol=0,abs_tol=8*math.ulp(.05))
    assert value(after,1,2)['value']==2*value(after,1,1)['value']
    page.locator('[data-ref=btnUndo]').click();assert save(page,pid)['slides']==before['slides']
    page.locator('[data-ref=btnRedo]').click();assert save(page,pid)['slides']==newer['slides']
    page.reload();cell(page,1,1).click();assert project(page,pid)['slides']==newer['slides']
    evidence(page,'two-refreshes-newer-wins',newer)
