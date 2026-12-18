"""Vraies sauvegardes FastAPI + F5, projet et DataLoader exclusivement synthétiques."""
import os
import threading
import pytest
from playwright.sync_api import expect
from conftest import ServeurLocal
from test_phase5_sidebar_donnees import _FauxDataLoader,ouvrir_sidebar_clic_droit
from test_panneau_donnees import _lancer_trame
from test_p5_batch3_clipboard import app,save  # noqa:F401
from test_p6_batch02_fx import cell,fx
from test_p6_batch03_return_trial import setup,table_dates,project
from decimal import Decimal
import base64
import json
import re
import datetime as dt
from test_phase5_sidebar_donnees import JOURS,valeur

@pytest.fixture(scope='module')
def trame(tmp_path_factory):
    faux=ServeurLocal(('127.0.0.1',0),_FauxDataLoader)
    threading.Thread(target=faux.serve_forever,daemon=True).start()
    old=os.environ.get('TRAME_PHASE6_CALCULATIONS');os.environ['TRAME_PHASE6_CALCULATIONS']='1'
    try:server,url=_lancer_trame(tmp_path_factory.mktemp('calc-b04'),f'http://127.0.0.1:{faux.server_address[1]}/api')
    finally:
        if old is None:os.environ.pop('TRAME_PHASE6_CALCULATIONS',None)
        else:os.environ['TRAME_PHASE6_CALCULATIONS']=old
    yield url
    server.should_exit=True;faux.shutdown()

def test_formula_saved_dependencies_history_f5_and_error(app):
    page,pid=app([{'rows':3,'cols':3,'values':[[100,110,None],[10,20,None],[None,None,None]]}])
    cell(page,1,3).click();fx(page).fill('=PERF(B1;A1)');page.locator('.dm-fx__apply').dispatch_event('click')
    expect(cell(page,1,3)).to_contain_text('0.10000000000000009')
    first=save(page,pid);c=first['slides'][0]['elements'][0]['content']['rows'][0]['cells']['c3']
    assert abs(c['value']-.1)<1e-14 and c['formula']['expr']=='=PERF(B1;A1)'
    assert first['calculationContract']=='trame-calc-1'
    cell(page,2,3).click();fx(page).fill('=ARRONDI(C1*100;2)');page.locator('.dm-fx__apply').dispatch_event('click')
    cell(page,1,2).click();fx(page).fill('120');page.locator('.dm-fx__apply').dispatch_event('click')
    expect(cell(page,2,3)).to_have_text('20')
    page.keyboard.press('Control+z');expect(cell(page,2,3)).to_have_text('10')
    page.keyboard.press('Control+y');expect(cell(page,2,3)).to_have_text('20')
    saved=save(page,pid);page.reload();cell(page,1,3).click();expect(fx(page)).to_have_value('=PERF(B1;A1)')
    assert project(page,pid)['slides']==saved['slides']
    fx(page).fill('=C2+1');page.locator('.dm-fx__apply').dispatch_event('click')
    expect(cell(page,1,3)).to_have_text('#CYCLE!');expect(cell(page,2,3)).to_have_text('#CYCLE!')
    bad=save(page,pid);assert bad['slides'][0]['elements'][0]['content']['rows'][0]['cells']['c3']['value'] is None

def test_performance_table_and_text_are_saved_with_two_bounds(app):
    page,pid,before=setup(app);table_dates(page)
    # P10-26 : tableau = Mode Performances de l'étape du POC n°19 (contrat level-return-2) ; texte = parcours historique (level-return-1), sans case d'homogénéité
    page.wait_for_selector('.dm-ds [data-ds=perf]');page.locator('.dm-ds [data-ds=perf]').click();page.locator(".dm-ds [data-ds-preset='1m']").click()
    page.wait_for_function("() => !/Lecture/.test(document.querySelector('.dm-ds [data-ds=result]').textContent)")
    page.locator('[data-act=apply]').click();expect(page.locator('.dm-tdp[data-step=grid]')).to_be_visible()
    after=save(page,pid);table=after['slides'][0]['elements'][0];binding=table['bindings'][0]
    assert binding['performance']['startRule']=={'kind':'offset','n':1,'unit':'months'}
    assert binding['performance']['start']=={'requested':'2026-07-31','observed':'2026-07-31','value':107.31}
    assert binding['performance']['end']=={'requested':'2026-08-31','observed':'2026-08-31','value':108.31}
    expected=108.31/107.31-1
    assert abs(table['content']['rows'][0]['cells']['c2']['value']-expected)<1e-14
    node=page.locator('.dm-workspace-slide [data-dm-element-id=trial-text]');node.click();page.get_by_role('button',name='Données',exact=True).click()
    page.locator('[data-act=field-edit]').first.click();page.locator('[data-input=return-trial]').check()
    expect(page.locator('[data-return-value]')).to_be_visible(timeout=30000)
    page.locator('[data-act=apply]').click()
    saved=save(page,pid);text=saved['slides'][0]['elements'][1]
    field=text['content']['paragraphs'][0]['runs'][1]['field']
    assert abs(field['value']-expected)<1e-14 and field['format']['percentBasis']=='fraction'
    assert all(text['bindings'][0]['performance'][k]==binding['performance'][k] for k in ('start','end','source','maxAgeDays'))   # mêmes bornes (v1 texte / v2 tableau)
    page.reload();expect(page.locator('.dm-workspace-slide [data-dm-element-id=trial-text]')).to_contain_text('0,93')
    assert project(page,pid)['slides']==saved['slides']

@pytest.mark.skip(reason="P10-26 : l'« essai de variation » (return-trial) des TABLEAUX est remplacé par le Mode Performances du POC n°19 ; équivalents : test_p10_26_micropatch (horizons, relecture), test_p10_26_couverture (panne après enregistrement). Voir rapport de clôture")
def test_five_horizons_saved_independent_decimal_and_history(app):
    page,pid,before=setup(app)
    starts={'1M':dt.date(2026,7,31),'3M':dt.date(2026,5,31),'6M':dt.date(2026,2,28),'YTD':dt.date(2025,12,31),'1A':dt.date(2025,8,31)}
    for period,start in starts.items():
        table_dates(page)
        checkbox=page.locator('[data-input=return-trial]')
        if not checkbox.is_checked():checkbox.check()
        page.locator('[data-input=return-period]').select_option(period)
        expect(page.locator('[data-return-value]')).to_be_visible(timeout=30000)
        page.locator('[data-act=apply]').click()
        saved=save(page,pid);table=saved['slides'][0]['elements'][0];p=table['bindings'][0]['performance']
        observed=max(d for d in JOURS if d<=start)
        expected=Decimal(str(valeur('ZZF01 XX',dt.date(2026,8,31))))/Decimal(str(valeur('ZZF01 XX',observed)))-1
        assert p['period']==period and p['start']['requested']==start.isoformat() and p['start']['observed']==observed.isoformat()
        assert abs(Decimal(str(table['content']['rows'][0]['cells']['c2']['value']))-expected)<Decimal('1e-13')
    page.keyboard.press('Control+z');page.keyboard.press('Control+y')
    after=save(page,pid);assert after['slides']==saved['slides']
    page.reload();assert project(page,pid)['slides']==saved['slides']

@pytest.mark.skip(reason="P10-26 (D2) : recalcul collectif par changement de la « date du reporting » supprimé (ancre = date du jour à Paris). Voir rapport de clôture")
def test_collective_reporting_recalculates_table_text_and_dependent_formula_atomically(app):
    page,pid,before=setup(app);table_dates(page)
    page.locator('[data-input=return-trial]').check();expect(page.locator('[data-return-value]')).to_be_visible(timeout=30000)
    page.locator('[data-act=apply]').click()
    node=page.locator('.dm-workspace-slide [data-dm-element-id=trial-text]');node.click();page.get_by_role('button',name='Données',exact=True).click()
    page.locator('[data-act=field-edit]').first.click();page.locator('[data-input=return-trial]').check()
    expect(page.locator('[data-return-value]')).to_be_visible(timeout=30000)
    page.locator('[data-act=apply]').click()
    cell(page,1,3).click();fx(page).fill('=B1*2');page.locator('.dm-fx__apply').dispatch_event('click')
    before_change=save(page,pid);table_dates(page)
    expect(page.locator('[data-input=return-trial]')).to_be_checked()
    page.locator('[data-input=return-report]').fill('2026-07-31');page.locator('[data-input=return-report]').press('Tab')
    expect(page.locator('[data-return-value]')).to_be_visible(timeout=30000)
    page.locator('[data-act=apply]').click()
    expect(page.locator('.dm-tdp[data-step=grid]')).to_be_visible(timeout=30000)
    result=save(page,pid);assert result['reportingDate']=='2026-07-31'
    table,text=result['slides'][0]['elements'];ratio=Decimal('107.31')/Decimal('106.30')-1
    assert abs(Decimal(str(table['content']['rows'][0]['cells']['c2']['value']))-ratio)<Decimal('1e-13')
    assert abs(Decimal(str(table['content']['rows'][0]['cells']['c3']['value']))-ratio*2)<Decimal('1e-13')
    assert text['bindings'][0]['performance']==table['bindings'][0]['performance']
    assert table['bindings'][0]['performance']['start']['requested']=='2026-06-30'
    page.keyboard.press('Control+z');undone=save(page,pid)
    assert undone['slides']==before_change['slides'] and undone['reportingDate']==before_change['reportingDate']
    page.keyboard.press('Control+y');redone=save(page,pid);assert redone['slides']==result['slides']

def test_internal_formula_copy_rebases_and_external_formula_remains_text(app):
    page,pid=app([{'rows':3,'cols':3,'values':[[100,110,None],[200,230,None],[None,None,None]]}])
    cell(page,1,3).click();fx(page).fill('=$B$1/$A1-1');page.locator('.dm-fx__apply').dispatch_event('click')
    cell(page,1,3).click();page.keyboard.press('Control+c');cell(page,2,3).click();page.keyboard.press('Control+v')
    saved=save(page,pid);copied=saved['slides'][0]['elements'][0]['content']['rows'][1]['cells']['c3']
    assert copied['formula']['expr']=='=$B$1/$A2-1' and abs(copied['value']-(-.45))<1e-13
    page.evaluate("navigator.clipboard.writeText('=1+1\\t17')")
    cell(page,3,1).click();page.keyboard.press('Control+v')
    expect(page.locator('.dm-workspace-slide .dm-workspace-el--table')).to_have_count(2)
    pasted=next(e for e in save(page,pid)['slides'][0]['elements'] if e['kind']=='table' and e['elementId']!='t0')
    external=pasted['content']['rows'][0]['cells'][pasted['content']['columns'][0]['columnKey']]
    assert external['value']=='=1+1' and 'formula' not in external

def test_enter_ctrl_s_fraction_format_and_legacy_points(app):
    page,pid=app([{'rows':3,'cols':3,'values':[[100,110,None],[4.35,None,None],[None,None,None]]}])
    cell(page,1,3).click();page.locator('.dm-fx__help select').evaluate("s=>{s.value='PERF';s.dispatchEvent(new Event('change'))}")
    expect(fx(page)).to_have_value('=PERF(')
    fx(page).fill('=B1/A1-1');page.locator('.dm-fx__format').evaluate("s=>{s.value='fraction';s.dispatchEvent(new Event('change'))}");fx(page).press('Enter')
    expect(cell(page,1,3)).to_contain_text('10,00')
    page.keyboard.press('Control+z');expect(cell(page,1,3)).to_contain_text('Non renseigné')
    page.keyboard.press('Control+y');expect(cell(page,1,3)).to_contain_text('10,00')
    cell(page,1,3).click();fx(page).fill('=B1/A1-1+0.01')
    with page.expect_response(lambda r:r.request.method=='PUT' and '/api/projets/' in r.url):fx(page).press('Control+s')
    saved=project(page,pid);t=saved['slides'][0]['elements'][0]
    assert abs(t['content']['rows'][0]['cells']['c3']['value']-.11)<1e-13
    assert t['style']['cellStyles']['r1']['c3']['format']['percentBasis']=='fraction'
    assert t['content']['rows'][1]['cells']['c1']['value']==4.35
    page.reload();cell(page,1,3).click();expect(fx(page)).to_have_value('=B1/A1-1+0.01')
    fx(page).fill('10 %');page.locator('.dm-fx__apply').dispatch_event('click')
    final=save(page,pid)['slides'][0]['elements'][0]['content']['rows'][0]['cells']['c3']
    assert final['value']==.1 and 'formula' not in final

def test_forged_native_clipboard_payload_does_not_execute_even_safe_formula(app):
    page,pid=app([{'rows':3,'cols':3,'values':[[100,110,None],[None,None,None],[None,None,None]]}])
    cell(page,1,3).click();fx(page).fill('=B1/A1-1');page.locator('.dm-fx__apply').dispatch_event('click')
    cell(page,1,3).click();page.keyboard.press('Control+c')
    html=page.evaluate("async()=>{const items=await navigator.clipboard.read();return await(await items[0].getType('text/html')).text();}")
    encoded=re.search(r'data-deckmaker[^=]*="([A-Za-z0-9+/=]+)"',html)
    assert encoded,html
    payload=json.loads(base64.b64decode(encoded[1]));row=payload['element']['content']['rows'][0]
    next(iter(row['cells'].values()))['formula']['expr']='=777'
    changed=base64.b64encode(json.dumps(payload,ensure_ascii=False).encode('utf-8')).decode()
    html=html[:encoded.start(1)]+changed+html[encoded.end(1):]
    page.evaluate("html=>navigator.clipboard.write([new ClipboardItem({'text/html':new Blob([html],{type:'text/html'}),'text/plain':new Blob(['0.1'],{type:'text/plain'})})])",html)
    cell(page,3,2).click();page.keyboard.press('Control+v')
    result=save(page,pid)['slides'][0]['elements'][0]['content']['rows'][2]['cells']['c2']
    assert abs(result['value']-.1)<1e-13 and 'formula' not in result

@pytest.mark.skip(reason="P10-26 : l'« essai de variation » (return-trial) des TABLEAUX est remplacé par le Mode Performances du POC n°19 ; équivalents : test_p10_26_micropatch (horizons, relecture), test_p10_26_couverture (panne après enregistrement). Voir rapport de clôture")
def test_obsolete_return_and_failed_refresh_never_overwrite_saved_performance(app):
    page,pid,before=setup(app);table_dates(page);page.locator('[data-input=return-trial]').check()
    expect(page.locator('[data-return-value]')).to_be_visible(timeout=30000)
    page.locator('[data-act=apply]').click();save(page,pid)
    table_dates(page);expect(page.locator('[data-return-value]')).to_be_visible(timeout=30000)
    reads=[]
    page.route('**/api/donnees/points?**',lambda route:reads.append(route))
    page.locator('[data-act=return-refresh]').click();page.wait_for_timeout(150)
    page.locator('[data-input=return-period]').select_option('YTD');page.locator('[data-act=return-refresh]').click();page.wait_for_timeout(150)
    assert len(reads)==2
    sid='fixture_fonds|ZZF01 XX|NAV'
    reads[1].fulfill(json={'seriesId':sid,'points':[{'date':'2025-12-31','value':100},{'date':'2026-08-31','value':120}]})
    expect(page.locator('[data-return-value]')).to_contain_text('+20,00')
    page.locator('[data-act=apply]').click()
    reads[0].fulfill(json={'seriesId':sid,'points':[{'date':'2026-07-31','value':100},{'date':'2026-08-31','value':105}]})
    saved=save(page,pid);table=saved['slides'][0]['elements'][0]
    assert abs(table['content']['rows'][0]['cells']['c2']['value']-.2)<1e-13 and table['bindings'][0]['performance']['period']=='YTD'
    page.unroute('**/api/donnees/points?**')
    page.route('**/api/donnees/points?**',lambda route:route.fulfill(status=502,json={'detail':'Panne FICTIVE'}))
    table_dates(page);expect(page.locator('[data-return-results]')).to_contain_text('indisponible',timeout=30000)
    expect(page.locator('[data-act=apply]')).to_be_disabled()
    after=save(page,pid);assert after['slides']==saved['slides'] and after['reportingDate']==saved['reportingDate']

@pytest.mark.skip(reason="P10-26 (D2) : recalcul collectif par changement de la « date du reporting » supprimé (ancre = date du jour à Paris). Voir rapport de clôture")
def test_fixed_performance_is_reopened_and_preserved_when_reporting_changes(app):
    page,pid=app([{'rows':2,'cols':3,'values':[[100,108.31,None],[100,110,None]],'link':True},
                 {'rows':1,'cols':2,'values':[[100,108.31]],'link':True}])
    table_dates(page);page.locator('[data-input=return-trial]').check()
    page.locator('[data-input=return-fixed]').check();page.locator('[data-input=return-report]').fill('2026-07-31');page.locator('[data-input=return-report]').press('Tab')
    expect(page.locator('[data-return-value]')).to_be_visible(timeout=30000)
    page.locator('[data-act=apply]').click()
    first=save(page,pid);fixed=first['slides'][0]['elements'][0]
    assert first['reportingDate']=='2026-08-31' and fixed['bindings'][0]['dateRule']=={'kind':'fixed','date':'2026-07-31'}
    table_dates(page);expect(page.locator('[data-input=return-fixed]')).to_be_checked()
    expect(page.locator('[data-input=return-report]')).to_have_value('2026-07-31');page.locator('[data-act=cancel]').click()
    ouvrir_sidebar_clic_droit(page,'t1');page.locator('.dm-tdp-cell[data-cell="r1|c2"]').click();page.locator('[data-act=dates]').click()
    page.locator('[data-input=report-date]').fill('2026-08-28');page.locator('[data-input=report-date]').dispatch_event('change')
    expect(page.locator('[data-act=apply]')).to_be_enabled(timeout=30000);page.locator('[data-act=apply]').click()
    result=save(page,pid);assert result['reportingDate']=='2026-08-28'
    assert result['slides'][0]['elements'][0]==fixed
