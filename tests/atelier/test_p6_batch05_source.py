"""Parcours réels PERF_SOURCE, sauvegarde, historique, sécurité et actualisation."""
import os
import threading
from decimal import Decimal
from pathlib import Path
import pytest
from playwright.sync_api import expect
from conftest import ServeurLocal
from test_phase5_sidebar_donnees import _FauxDataLoader,ouvrir_sidebar_clic_droit,relier,JOURS,valeur
from test_panneau_donnees import _lancer_trame
from test_p5_batch3_clipboard import app,save,paste  # noqa:F401
from test_p6_batch02_fx import cell,fx
from test_p6_batch03_return_trial import project
import datetime as dt
import base64
import json
import re

@pytest.fixture(scope='module')
def trame(tmp_path_factory):
    faux=ServeurLocal(('127.0.0.1',0),_FauxDataLoader)
    threading.Thread(target=faux.serve_forever,daemon=True).start()
    names=['TRAME_PHASE6_CALCULATIONS','TRAME_PHASE6_FORMULA_SOURCES'];old={n:os.environ.get(n) for n in names}
    for n in names:os.environ[n]='1'
    try:server,url=_lancer_trame(tmp_path_factory.mktemp('source-b05'),f'http://127.0.0.1:{faux.server_address[1]}/api')
    finally:
        for n,v in old.items():
            if v is None:os.environ.pop(n,None)
            else:os.environ[n]=v
    yield url
    server.should_exit=True;faux.shutdown()

def formula(page,row,col,expr):
    cell(page,row,col).click();fx(page).fill(expr);page.locator('.dm-fx__apply').dispatch_event('click')

def begin(page,col='c1',table='t0'):
    ouvrir_sidebar_clic_droit(page,table);page.locator(f'.dm-tdp-cell[data-cell="r1|{col}"]').click()

def associate(page,ticker='ZZF01 XX',col='c1'):
    begin(page,col);relier(page,ticker)
    expect(page.locator('[data-return-value]')).to_be_visible(timeout=30000)
    # P10-26 (arbitrage du 20/11) : plus de case « série homogène » pour PERF_SOURCE / PERF_YTD
    confirm=page.locator('[data-input=confirm-replace]')
    if confirm.count():confirm.check()
    page.locator('[data-act=apply]').click()
    expect(page.locator('.dm-tdp[data-step=grid]')).to_be_visible()

def setup_source(app,period='1M'):
    page,pid=app([{'rows':3,'cols':3,'values':[[None,None,None],[100,110,None],[None,None,None]],
        'layout':{'x':.03,'y':.1,'width':.65,'height':.3,'rotation':0}}])
    formula(page,1,1,f'=PERF_SOURCE("{period}")')
    expect(cell(page,1,1)).to_have_text('#SOURCE!')
    associate(page)
    return page,pid

@pytest.mark.parametrize('period',['1M','3M','6M','YTD','1A'])
def test_source_two_bounds_saved_f5_decimal_and_dependency(app,period):
    page,pid=setup_source(app,period)
    formula(page,1,2,'=A1*2')
    saved=save(page,pid);e=saved['slides'][0]['elements'][0];c=e['content']['rows'][0]['cells']['c1'];b=e['bindings'][0]
    assert saved['formulaSourceContract']=='trame-source-1' and c['bindingId'] is None
    assert c['formula']['sourceBindingId']==b['bindingId'] and b['role']=='series' and b['performance']['period']==period
    p=b['performance'];starts={'1M':'2026-07-31','3M':'2026-05-31','6M':'2026-02-28','YTD':'2025-12-31','1A':'2025-08-31'}
    observed=max(d for d in JOURS if d<=dt.date.fromisoformat(starts[period]))
    assert p['start']['requested']==starts[period] and p['start']['observed']==observed.isoformat()
    assert p['end']['requested']==p['end']['observed']=='2026-08-31'
    expected=Decimal(str(valeur('ZZF01 XX',dt.date(2026,8,31))))/Decimal(str(valeur('ZZF01 XX',observed)))-1
    assert abs(Decimal(str(c['value']))-expected)<Decimal('1e-13')
    assert e['content']['rows'][0]['cells']['c2']['value']==2*c['value']
    reads=[];page.on('request',lambda r:reads.append(r.url) if '/api/donnees/points' in r.url else None)
    page.reload();cell(page,1,1).click();expect(fx(page)).to_have_value(f'=PERF_SOURCE("{period}")')
    assert not reads,'F5 ne doit pas relire automatiquement les historiques'
    assert project(page,pid)['slides']==saved['slides']
    if period=='1M':
        out=os.environ.get('TRAME_B04_AUDIT_DIR')
        if out:
            path=Path(out)/'captures/source-sauvegardee-f5.png';path.parent.mkdir(parents=True,exist_ok=True);page.screenshot(path=str(path),full_page=True)

@pytest.mark.skip(reason="P10-26 (D2) : recalcul collectif par changement de la « date du reporting » supprimé (ancre = date du jour à Paris). Voir rapport de clôture")
def test_reporting_refresh_undo_redo_and_unlink(app):
    page,pid=setup_source(app);formula(page,1,2,'=A1*2');before=save(page,pid)
    begin(page);page.locator('[data-act=dates]').click()
    page.locator('[data-input=return-report]').fill('2026-07-31');page.locator('[data-input=return-report]').press('Tab')
    expect(page.locator('[data-return-value]')).to_be_visible(timeout=30000)
    page.locator('[data-act=apply]').click()
    after=save(page,pid);assert after['reportingDate']=='2026-07-31'
    c=after['slides'][0]['elements'][0]['content']['rows'][0]['cells'];assert c['c2']['value']==c['c1']['value']*2
    assert after['slides']!=before['slides']
    page.locator('[data-ref=btnUndo]').click();assert save(page,pid)['slides']==before['slides']
    page.locator('[data-ref=btnRedo]').click();assert save(page,pid)['slides']==after['slides']
    begin(page);page.locator('[data-act=ask-unlink]').click()
    # La confirmation existante est affichée avant toute déliaison.
    page.locator('[data-act=unlink]').click()
    expect(cell(page,1,1)).to_have_text('#SOURCE!');expect(cell(page,1,2)).to_have_text('#SOURCE!')
    unlinked=save(page,pid);assert not unlinked['slides'][0]['elements'][0]['bindings']
    page.locator('[data-ref=btnUndo]').click();assert save(page,pid)['slides']==after['slides']

def test_all_twelve_functions_persist_in_dependencies(app):
    page,pid=setup_source(app)
    expressions=[('=PERF(B2;A2)',.1),('=SOMME(A2:B2)',210),('=MOYENNE(A2:B2)',105),('=MIN(A2:B2)',100),('=MAX(A2:B2)',110),
        ('=NB(A2:B2)',2),('=SI(A2>0;7;1/0)',7),('=SIERREUR(1/0;9)',9),('=ARRONDI(2,675;2)',2.68),('=ABS(-25)',25),('=SOMMEPROD(A2:B2;A2:B2)',22100)]
    for expr,expected in expressions:
        formula(page,2,3,expr);formula(page,3,3,'=C2*2')
        s=save(page,pid);c=s['slides'][0]['elements'][0]['content']['rows']
        assert abs(c[1]['cells']['c3']['value']-expected)<1e-12
        assert abs(c[2]['cells']['c3']['value']-2*expected)<1e-12
        page.reload();cell(page,2,3).click();expect(fx(page)).to_have_value(expr)
    assert s['slides'][0]['elements'][0]['content']['rows'][0]['cells']['c1']['formula']['state']=='valid'

def test_internal_copy_retains_unique_source_and_external_is_text(app):
    page,pid=setup_source(app);cell(page,1,1).click();page.keyboard.press('Control+c')
    cell(page,3,1).click();page.keyboard.press('Control+v')
    saved=save(page,pid);e=saved['slides'][0]['elements'][0];a=e['content']['rows'][0]['cells']['c1'];b=e['content']['rows'][2]['cells']['c1']
    assert a['value']==b['value'] and a['formula']['sourceBindingId']!=b['formula']['sourceBindingId']
    assert len(e['bindings'])==2
    cell(page,1,1).click();page.keyboard.press('Control+c')
    html=page.evaluate("async()=>{const items=await navigator.clipboard.read();return await(await items[0].getType('text/html')).text();}")
    encoded=re.search(r'data-deckmaker[^=]*="([A-Za-z0-9+/=]+)"',html);assert encoded
    packet=json.loads(base64.b64decode(encoded[1]));next(iter(packet['element']['content']['rows'][0]['cells'].values()))['formula']['expr']='=777'
    changed=base64.b64encode(json.dumps(packet,ensure_ascii=False).encode()).decode();html=html[:encoded.start(1)]+changed+html[encoded.end(1):]
    page.evaluate("h=>navigator.clipboard.write([new ClipboardItem({'text/html':new Blob([h],{type:'text/html'}),'text/plain':new Blob(['0.1'],{type:'text/plain'})})])",html)
    cell(page,3,2).click();page.keyboard.press('Control+v')
    forged=save(page,pid)['slides'][0]['elements'][0]['content']['rows'][2]['cells']['c2']
    assert forged['value']==a['value'] and 'formula' not in forged
    paste(page,'=PERF_SOURCE("1M")\ttexte')
    s=save(page,pid);new=s['slides'][0]['elements'][-1]
    assert all(not cell.get('formula') for row in new['content']['rows'] for cell in row['cells'].values())

def test_late_response_and_aborted_refresh_do_not_mask_failure(app):
    page,pid=setup_source(app);formula(page,1,1,'=SIERREUR(PERF_SOURCE("1M");0)');save(page,pid)
    begin(page);page.locator('[data-act=dates]').click();expect(page.locator('[data-return-value]')).to_be_visible(timeout=30000)
    reads=[];page.route('**/api/donnees/points?**',lambda route:reads.append(route))
    page.locator('[data-act=return-refresh]').click();page.wait_for_timeout(150)
    page.locator('[data-input=return-period]').select_option('YTD');page.locator('[data-act=return-refresh]').click();page.wait_for_timeout(150)
    assert len(reads)==2
    sid='fixture_fonds|ZZF01 XX|NAV'
    reads[1].fulfill(json={'seriesId':sid,'points':[{'date':'2025-12-31','value':100},{'date':'2026-08-31','value':120}]})
    expect(page.locator('[data-return-value]')).to_contain_text('+20,00')
    page.locator('[data-act=apply]').click()
    reads[0].fulfill(json={'seriesId':sid,'points':[{'date':'2026-07-31','value':100},{'date':'2026-08-31','value':105}]})
    saved=save(page,pid);c=saved['slides'][0]['elements'][0]['content']['rows'][0]['cells']['c1']
    assert abs(c['value']-.2)<1e-13 and c['formula']['expr']=='=SIERREUR(PERF_SOURCE("YTD");0)'
    page.unroute('**/api/donnees/points?**');page.route('**/api/donnees/points?**',lambda route:route.abort('failed'))
    begin(page);page.locator('[data-act=dates]').click()
    expect(page.locator('[data-return-results]')).to_contain_text('indisponible',timeout=30000)
    expect(page.locator('[data-act=apply]')).to_be_disabled()
    after=save(page,pid);assert after['slides']==saved['slides'] and after['reportingDate']==saved['reportingDate']

@pytest.mark.skip(reason="P10-26 (D2) : recalcul collectif par changement de la « date du reporting » supprimé (ancre = date du jour à Paris). Voir rapport de clôture")
def test_reporting_collects_direct_cell_text_and_formula_source(app):
    from test_p6_batch03_return_trial import setup
    page,pid,_=setup(app)
    formula(page,1,3,'=PERF_SOURCE("1M")');associate(page,col='c3');formula(page,2,3,'=C1*2')
    before=save(page,pid);begin(page,col='c3');page.locator('[data-act=dates]').click()
    page.locator('[data-input=return-report]').fill('2026-07-31');page.locator('[data-input=return-report]').press('Tab')
    expect(page.locator('[data-return-value]')).to_be_visible(timeout=30000)
    page.locator('[data-act=apply]').click()
    expect(page.locator('.dm-tdp[data-step=grid]')).to_be_visible()
    after=save(page,pid);assert after['reportingDate']=='2026-07-31'
    table,text=after['slides'][0]['elements'];c=table['content']['rows'];expected=Decimal('107.31')/Decimal('106.30')-1
    assert c[0]['cells']['c2']['value']==107.31
    assert abs(Decimal(str(c[0]['cells']['c3']['value']))-expected)<Decimal('1e-13')
    assert c[1]['cells']['c3']['value']==2*c[0]['cells']['c3']['value']
    assert text['content']['paragraphs'][0]['runs'][1]['field']['value']==107.31
    page.locator('[data-ref=btnUndo]').click();undone=save(page,pid)
    assert undone['slides']==before['slides'] and undone['reportingDate']==before['reportingDate']
    page.locator('[data-ref=btnRedo]').click();assert save(page,pid)['slides']==after['slides']

def test_source_replacement_is_explicit_and_keeps_expression(app):
    page,pid=setup_source(app);before=save(page,pid);associate(page,ticker='ZZF05 XX')
    after=save(page,pid);a=before['slides'][0]['elements'][0];b=after['slides'][0]['elements'][0]
    assert a['bindings'][0]['bindingId']==b['bindings'][0]['bindingId']
    assert b['bindings'][0]['seriesId'].endswith('|ZZF05 XX|NAV')
    assert a['content']['rows'][0]['cells']['c1']['formula']['expr']==b['content']['rows'][0]['cells']['c1']['formula']['expr']
    page.locator('[data-ref=btnUndo]').click();assert save(page,pid)['slides']==before['slides']

@pytest.mark.skip(reason="P10-26 (D2) : recalcul collectif par changement de la « date du reporting » supprimé (ancre = date du jour à Paris). Voir rapport de clôture")
def test_fixed_source_is_excluded_from_collective_reporting(app):
    page,pid=app([{'rows':2,'cols':3,'values':[[None,108.31,None],[100,110,None]],'link':True}])
    formula(page,1,1,'=PERF_SOURCE("1M")');associate(page)
    begin(page);page.locator('[data-act=dates]').click();page.locator('[data-input=return-fixed]').check()
    page.locator('[data-input=return-report]').fill('2026-07-31');page.locator('[data-input=return-report]').press('Tab')
    expect(page.locator('[data-return-value]')).to_be_visible(timeout=30000)
    page.locator('[data-act=apply]').click()
    before=save(page,pid);e=before['slides'][0]['elements'][0];source=next(b for b in e['bindings'] if b['role']=='series')
    assert source['dateRule']=={'kind':'fixed','date':'2026-07-31'}
    begin(page,col='c2');page.locator('[data-act=dates]').click()
    page.locator('[data-input=report-date]').fill('2026-08-28');page.locator('[data-input=report-date]').dispatch_event('change')
    expect(page.locator('[data-act=apply]')).to_be_enabled(timeout=30000);page.locator('[data-act=apply]').click()
    after=save(page,pid);assert after['reportingDate']=='2026-08-28'
    e=after['slides'][0]['elements'][0];assert next(b for b in e['bindings'] if b['role']=='series')==source
    assert e['content']['rows'][0]['cells']['c1']['value']==before['slides'][0]['elements'][0]['content']['rows'][0]['cells']['c1']['value']
