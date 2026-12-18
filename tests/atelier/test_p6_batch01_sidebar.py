"""Phase 6 batch 01: actual FastAPI/Edge, deterministic fake DataLoader, synthetic projects."""
import copy
import json
import os
from pathlib import Path
import re

import pytest
from trame import projets
from trame_api import VERSION_STATIQUE
from test_p5_batch3_clipboard import app, trame, save  # noqa: F401


@pytest.fixture
def p6app(app):
    page,pid=app([{'rows':3,'cols':5,'values':[[None]*5 for _ in range(3)],'layout':{'x':.03,'y':.1,'width':.58,'height':.45,'rotation':0}}])
    page.evaluate("""async id=>{
      const p=await(await fetch('/api/projets/'+id)).json(),t=p.slides[0].elements[0];
      t.description='Description historique conservee';p.reportingDate='2026-08-31';
      t.bindings=[1,2,3].map((n)=>({bindingId:'link-'+n,role:'cell',label:'NAV fictive '+n,seriesId:'fixture_fonds|ZZF0'+n+' XX|NAV',universeId:'fixture_fonds',dateRule:{kind:'report'},observation:{requested:'2026-08-31',observed:'2026-08-31'}}));
      [108.31,208.31,308.31].forEach((v,i)=>{t.content.rows[0].cells['c'+(i+1)]={value:v,bindingId:'link-'+(i+1)};});
      t.content.rows[2].cells.c5={value:'Manuel intact',bindingId:null};
      t.style.cellStyles={r1:{c1:{bold:true,color:'#123456',format:{kind:'number',decimals:6,currency:null}},c2:{format:{kind:'currency',decimals:2,currency:'EUR'}},c3:{italic:true,format:{kind:'percent',decimals:2,currency:null}}}};
      const r=await fetch('/api/projets/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,base:p.trame.revision,auteur:'Test'})});
      if(!r.ok)throw Error('Synthetic fixture rejected');
    }""",pid)
    page.reload();page.wait_for_selector('.dm-workspace-slide')
    return page,pid,save(page,pid)


def table(p):return p['slides'][0]['elements'][0]
def cell(page,r,c):return page.locator(f'.dm-workspace-slide [data-dm-element-id=t0] td[data-dm-row=r{r}][data-dm-col=c{c}]')
def grid(page,r,c):return page.locator(f'.dm-tdp-cell[data-cell="r{r}|c{c}"]')
def sidebar(page):
    cell(page,1,1).click();cell(page,1,1).click(button='right')
    page.locator('.dm-workspace-menu__label').filter(has_text=re.compile('^Ouvrir Données$')).click()
    page.wait_for_selector('.dm-tdp[data-step=grid]')


def capture(page,name):
    folder=os.environ.get('TRAME_P6_AUDIT_DIR')
    if folder:
        path=Path(folder)/'captures';path.mkdir(parents=True,exist_ok=True)
        page.screenshot(path=str(path/(name+'.png')),animations='disabled')


def test_p602_catalog_metadata_global_scroll_and_themes(p6app):
    page,pid,before=p6app;sidebar(page);page.locator('[data-act=link]').click()
    page.wait_for_selector('.dm-tdp-universe')
    assert page.locator('.dm-tdp-head__title p').count()==0
    u=page.locator('[data-universe=fixture_fonds]')
    assert u.locator('strong').inner_text()=='Fonds fictifs'
    assert u.evaluate("e=>getComputedStyle(e).textAlign")=='center'
    assert '31/08/2026' in u.inner_text()
    capture(page,'P6-02-univers-clair')
    u.click()
    assert page.locator('.dm-tdp-results th').all_text_contents()==['Ticker','Début','Fin','Fréquence']
    rows=page.locator('tr[data-series]');assert rows.count()==12
    row=rows.filter(has_text='ZZF01 XX')
    assert row.locator('strong').inner_text()=='ZZF01 XX'
    assert row.locator('td').all_text_contents()==['ZZF01 XXFonds fictif','02/01/2025','31/08/2026','QuotidienneActualisé le 31/08/2026']
    assert page.locator('.dm-tdp-results').evaluate("e=>getComputedStyle(e).overflowY")=='visible'
    assert page.locator('.dm-tdp-body').evaluate('e=>e.scrollHeight>e.clientHeight')
    rows.last.scroll_into_view_if_needed();assert rows.last.is_visible()
    page.get_by_role('button',name='Mode sombre',exact=True).click()
    assert page.evaluate("document.documentElement.getAttribute('data-theme')")=='dark'
    capture(page,'P6-02-catalogue-sombre')
    search=page.locator('[data-input=catalog-search]');search.fill('ZZF03');search.press('Enter')
    assert rows.count()==1;rows.first.press('Enter')
    assert rows.first.get_attribute('aria-selected')=='true'
    page.get_by_role('button',name='Choisir les dates',exact=False).click()
    assert page.locator('.dm-tdp[data-step=dates]').count()==1
    assert save(page,pid)['slides']==before['slides']


def test_p604_text_regex_compact_results_binding_and_reload(p6app):
    page,pid,before=p6app;sidebar(page);page.locator('[data-act=link]').click();page.wait_for_selector('.dm-tdp-universe')
    query=page.locator('[data-input=catalog-search]');rows=page.locator('tr[data-series]')
    query.fill('ZZF');assert page.locator('.dm-tdp-universes.is-compact').count()==1
    assert not page.locator('.dm-tdp-universe span').first.is_visible()
    query.press('Enter');assert rows.count()==10
    query.fill('ZZHOT');query.fill('ZZF04');query.press('Enter')
    page.wait_for_timeout(550);assert rows.count()==1;assert rows.first.locator('strong').inner_text()=='ZZF04 XX'
    for q in ('introuvable','[','<img src=x onerror=alert(1)>'):
        query.fill(q);query.press('Enter');assert rows.count()==0
        assert page.locator('[data-tdp-results] [role=status]').is_visible()
    assert page.locator('[data-tdp-results] img').count()==0
    query.fill('');query.press('Enter');assert rows.count()==0
    assert page.locator('.dm-tdp-universes.is-compact').count()==0
    page.locator('[data-input=catalog-regex]').check()
    query.fill('[');query.press('Enter');assert page.locator('[data-tdp-results] [role=alert]').is_visible()
    query.fill('^ZZF0[34]');query.press('Enter');page.wait_for_function("document.querySelectorAll('tr[data-series]').length===2")
    rows.filter(has_text='ZZF04 XX').click();assert page.locator('.dm-tdp-meta').count()==0
    capture(page,'P6-04-recherche-regex')
    page.get_by_role('button',name='Choisir les dates',exact=False).click()
    # P10-26 : étape Dates du POC n°19 ; nouveau lien = mode Performances (D5) -> niveau « Aujourd'hui », équivalent de l'ancienne règle « date du reporting »
    page.wait_for_selector('.dm-ds [data-ds=perf]');page.locator('.dm-ds [data-ds=perf]').click();page.locator(".dm-ds [data-ds-preset='today']").click()
    page.wait_for_function("() => !/Lecture/.test(document.querySelector('.dm-ds [data-ds=result]').textContent)")
    page.locator('[data-input=confirm-replace]').check()
    page.locator('[data-act=apply]').click();page.wait_for_selector('.dm-tdp[data-step=grid]')
    after=save(page,pid);t=table(after)
    assert t['content']['rows'][0]['cells']['c1']['value']==408.31
    assert t['bindings'][0]['seriesId']=='fixture_fonds|ZZF04 XX|NAV'
    assert t['style']==table(before)['style'];assert t['content']['rows'][2]==table(before)['content']['rows'][2]
    page.locator('[data-ref=btnUndo]').click();assert save(page,pid)['slides']==before['slides']
    page.locator('[data-ref=btnRedo]').click();assert save(page,pid)['slides']==after['slides']
    page.reload();page.wait_for_selector('.dm-workspace-slide');assert save(page,pid)['slides']==after['slides']


def test_p604_regex_worker_bounds_cancellation_and_stale_result(p6app):
    page,pid,before=p6app
    result=page.evaluate("""async()=>{
      const c=DeckMaker.catalog,rows=[{ticker:'a'.repeat(255)+'!',label:'synthetique'},{ticker:'WLSN',label:'fictif'}];
      const bad=await c.searchRegex('[',rows).promise;
      const nested=await c.searchRegex('(a+)+$',rows).promise;
      const long=await c.searchRegex('a'.repeat(10000),rows).promise;
      const slow=await c.searchRegex('^(a|aa)+$',rows).promise;
      const old=c.searchRegex('^(a|aa)+$',rows);old.cancel();
      const fresh=await c.searchRegex('^WLSN$',rows).promise;
      return {bad,nested,long,slow,old:await old.promise,fresh};
    }""")
    for key in ('bad','nested','long','slow'):assert result[key].get('error'),result
    assert 'interrompue' in result['slow']['error']
    assert result['old']=={'cancelled':True};assert result['fresh']['matches']==[{'ticker':'WLSN','label':'fictif'}]
    assert save(page,pid)['slides']==before['slides']


def navigation_objects(page,pid):
    page.evaluate("""async id=>{
      const p=await(await fetch('/api/projets/'+id)).json(),U=DeckMaker.utils;
      p.slides[0].elements[0].layout={x:.02,y:.03,width:.4,height:.3,rotation:0};
      for(const [kind,id,name,x,y] of [['table','manual-table','Tableau manuel',.52,.03],['chart','linked-chart','Graphique lie',.02,.43],['chart','manual-chart','Graphique manuel',.52,.43],['shape','shape','Forme manuelle',.7,.82]]){
        const e=U.createElement(kind);e.elementId=id;e.name=name;e.layout={x,y,width:.35,height:kind==='shape'?.1:.3,rotation:0};
        if(id==='linked-chart')Object.assign(e.bindings[0],{seriesId:'fixture_fonds|ZZF01 XX|NAV',universeId:'fixture_fonds'});
        p.slides[0].elements.push(e);
      }
      const r=await fetch('/api/projets/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,base:p.trame.revision,auteur:'Test'})});
      if(!r.ok)throw Error(await r.text());
    }""",pid)
    page.reload();page.wait_for_selector('.dm-workspace-slide');return save(page,pid)


def object_node(page,id):return page.locator('.dm-workspace-slide [data-dm-element-id="'+id+'"]')


def test_p603_context_switch_preview_and_keep_panel_open(p6app):
    page,pid,_=p6app;before=navigation_objects(page,pid);sidebar(page)
    page.locator('[data-act=dates]').click();page.locator(".dm-ds [data-ds-preset='1m']").click()   # P10-26 : même action dans l'étape du POC n°19
    page.wait_for_function("document.querySelector('.dm-ds [data-ds=result]').textContent.includes('107,31')")
    page.locator('[data-act=preview]').click();assert page.locator('.dm-workspace-el--apercu').count()==1
    object_node(page,'linked-chart').click()
    # P9-06 : un graphique ouvre sa sidebar Données (plus l'ancien panneau) ; l'aperçu du tableau est abandonné
    assert page.locator('.dm-cdp .dm-tdp-title').input_value()=='Graphique lie'
    assert page.locator('.dm-tdp[data-context=table]').count()==0;assert page.locator('.dm-workspace-el--apercu').count()==0
    object_node(page,'manual-table').click()
    assert page.locator('.dm-tdp-title').input_value()=='Tableau manuel'
    assert page.locator('.dm-tdp-linked-card').count()==0
    object_node(page,'manual-chart').click()
    assert page.locator('.dm-cdp .dm-tdp-title').input_value()=='Graphique manuel'
    object_node(page,'shape').click()
    assert page.locator('.dm-panel-data[data-dm-element-id=shape]').is_visible()
    page.locator('.dm-workspace-canvas').click(position={'x':5,'y':5})
    assert page.locator('.dm-workspace-panel').is_visible()
    assert page.locator('.dm-panel-data').get_attribute('data-dm-element-id')==''
    assert page.locator('.dm-workspace-panel__target').get_attribute('title') is None
    assert page.locator('.dm-panel-binding').count()==0
    capture(page,'P6-03-fond-panneau-ouvert')
    assert save(page,pid)['slides']==before['slides']
    page.reload();page.wait_for_selector('.dm-workspace-slide');assert save(page,pid)['slides']==before['slides']


@pytest.mark.parametrize('answer',['success','error'])
def test_p603_late_graph_read_never_applies_to_previous_target(p6app,answer):
    page,pid,_=p6app;before=navigation_objects(page,pid)
    object_node(page,'linked-chart').click()
    page.locator('.dm-workspace-ribbon').get_by_role('button',name='Données',exact=True).click()
    # P9-07 : Relier → Catalogue → Dates de la sidebar ; la lecture de la page Dates reste en attente
    page.locator('.dm-cdp .dm-cdp-choice').first.click();page.locator('.dm-cdp [data-act=link]').click()
    query=page.locator('.dm-cdp [data-input=catalog-search]');query.fill('ZZF04 XX');query.press('Enter')
    page.locator('.dm-cdp .dm-tdp-results tr[data-series="fixture_fonds|ZZF04 XX|NAV"]').click()
    pending=[]
    page.route(re.compile(r'/api/donnees/points(?:\?|$)'),lambda route:pending.append(route))
    page.locator('.dm-cdp .dm-tdp-foot [data-act=next]').click()
    page.wait_for_timeout(150);assert len(pending)==1
    cell(page,1,1).click();assert page.locator('.dm-tdp[data-step=grid]').is_visible()
    if answer=='success':pending[0].fulfill(status=200,content_type='application/json',body=json.dumps({'seriesId':'fixture_fonds|ZZF04 XX|NAV','points':[{'date':'2026-08-31','value':408.31}]}))
    else:pending[0].fulfill(status=502,content_type='application/json',body='{"detail":"Panne fictive tardive"}')
    page.wait_for_timeout(150)
    assert page.locator('.dm-tdp[data-step=grid]').is_visible()
    assert not page.locator('.atelier-choix').is_visible() and page.locator('.dm-cdp').count()==0
    assert save(page,pid)['slides']==before['slides']


@pytest.mark.skip(reason="P10-26 : bulles d'aide (« Aide : Date de départ »), 12 choix rapides et règles par cellule de l'ancienne étape Dates ; le POC n°19 interdit les blocs explicatifs. Voir rapport micro-patch, tableau des tests désactivés")
def test_p605_help_keyboard_five_rules_preview_history_and_reload(p6app):
    page,pid,before=p6app;sidebar(page);page.locator('[data-act=dates]').click()
    assert page.locator('.dm-tdp-presets button').count()==12
    button=page.get_by_role('button',name='Aide : Date de départ',exact=True)
    button.focus();button.press('Enter')
    tip=page.locator('#'+button.get_attribute('aria-describedby'));assert tip.is_visible()
    assert 'Jours calendaires' in tip.inner_text()
    assert button.get_attribute('aria-expanded')=='true'
    button.press('Escape');assert not tip.is_visible();assert page.locator('.dm-tdp[data-step=dates]').is_visible()
    assert page.request.get(page.url.split('/projets/')[0]+'/api/projets/'+pid).json()==before
    for preset,observed,raw in [('report','31/08/2026','108,31'),('1m','31/07/2026','107,31'),('ytd','31/12/2025','112,31'),('latest','31/08/2026','108,31')]:
        page.locator('[data-preset="'+preset+'"]').click()
        page.wait_for_function("([date,value])=>{const t=document.querySelector('[data-result]').textContent;return t.includes(date)&&t.includes(value)}",arg=[observed,raw])
        assert page.request.get(page.url.split('/projets/')[0]+'/api/projets/'+pid).json()==before
    page.locator('[data-preset=fixed]').click()
    fixed=page.locator('[data-cell-date]');fixed.fill('2026-08-29');fixed.press('Tab')
    page.wait_for_function("document.querySelector('[data-result]').textContent.includes('28/08/2026')")
    assert 'demandée 29/08/2026' in page.locator('[data-result]').inner_text()
    assert page.locator('.dm-tdp-body > p.dm-tdp-muted').count()==0
    capture(page,'P6-05-dates-epurees')
    page.locator('[data-act=preview]').click();assert page.locator('.dm-workspace-el--apercu').count()==1
    assert '108,280000' in cell(page,1,1).inner_text()
    assert page.request.get(page.url.split('/projets/')[0]+'/api/projets/'+pid).json()==before
    page.locator('[data-act=preview]').click();assert page.locator('.dm-workspace-el--apercu').count()==0
    page.get_by_role('button',name='Mode sombre',exact=True).click()
    page.get_by_role('button',name='Aide : Visualiser sur la slide',exact=True).hover()
    assert page.locator('[role=tooltip]:visible').count()==1
    capture(page,'P6-05-aide-sombre')
    page.locator('[data-act=apply]').click();page.wait_for_selector('.dm-tdp[data-step=grid]')
    after=save(page,pid);t=table(after);b=table(before)
    assert t['content']['rows'][0]['cells']['c1']=={'value':108.28,'bindingId':'link-1'}
    assert t['bindings'][0]['dateRule']=={'kind':'fixed','date':'2026-08-29'}
    assert t['bindings'][0]['observation']=={'requested':'2026-08-29','observed':'2026-08-28'}
    assert t['bindings'][1:]==b['bindings'][1:];assert t['style']==b['style'];assert t['content']['rows'][1:]==b['content']['rows'][1:]
    page.locator('[data-ref=btnUndo]').click();assert save(page,pid)['slides']==before['slides']
    page.locator('[data-ref=btnRedo]').click();assert save(page,pid)['slides']==after['slides']
    page.reload();page.wait_for_selector('.dm-workspace-slide');assert save(page,pid)['slides']==after['slides']


def test_integration_catalog_error_retry_slow_response_missing_metadata(p6app):
    page,pid,before=p6app
    data=page.request.get(page.url.split('/projets/')[0]+'/api/donnees/catalogue').json()
    u=copy.deepcopy(data['universes'][0]);u.update(universeId='igv',label='IGV',lastUpdateAt=None,coverageStart=None,coverageEnd=None,seriesCount=1)
    s=copy.deepcopy(data['series'][0]);s.update(seriesId='igv|WLSN|NAV',ticker='WLSN',universeId='igv',description='Description synthetique sans dates')
    s['metadata'].update(coverageStart=None,coverageEnd=None,observationFrequency=None,lastRefreshAt=None)
    delayed=[]
    def catalog(route):
        if 'forcer=true' in route.request.url:delayed.append(route)
        else:route.fulfill(status=502,content_type='application/json',body='{"detail":"Catalogue fictif indisponible"}')
    page.route(re.compile(r'/api/donnees/catalogue(?:\?|$)'),catalog)
    page.reload();page.wait_for_selector('.dm-workspace-slide');sidebar(page);page.locator('[data-act=link]').click()
    page.wait_for_selector('.dm-tdp [role=alert]');assert 'Catalogue indisponible' in page.locator('.dm-tdp [role=alert]').inner_text()
    page.locator('[data-act=retry]').click();page.wait_for_timeout(50);assert len(delayed)==1
    assert 'Chargement' in page.locator('.dm-tdp [role=status]').inner_text()
    query=page.locator('[data-input=catalog-search]');query.fill('WLSN');query.press('Enter')
    delayed[0].fulfill(status=200,content_type='application/json',body=json.dumps({'universes':[u],'series':[s]}))
    page.wait_for_selector('tr[data-series]')
    assert page.locator('.dm-tdp-universe strong').inner_text()=='Univers FUND_B'
    assert page.locator('.dm-tdp-universes.is-compact').count()==1
    assert page.locator('.dm-tdp-results td').all_text_contents()==['WLSNDescription synthetique sans dates','—','—','Non renseignée']
    assert page.locator('.dm-tdp-refresh-date').count()==0
    assert save(page,pid)['slides']==before['slides']


def test_integration_move_keeps_inherited_style_and_whole_payload(p6app):
    page,pid,before=p6app
    result=page.evaluate("""p=>{
      const e=structuredClone(p.slides[0].elements[0]),ops=DeckMaker.workspace.ops07,ref=[{row:'r2',col:'c1'}];
      e.content.rows[1].cells.c1={value:1.234567891,bindingId:null,formula:'=A1+1'};
      delete e.style.cellStyles;e.style.columnStyles.c1.format={kind:'number',decimals:6,currency:null};
      e.style.columnStyles.c4.format={kind:'percent',decimals:2,currency:null};e.style.rowStyles={r2:{bold:true,background:'#ABCDEF'}};
      const original=JSON.stringify(e),moved=ops.moveCells(e,ref,0,3);
      const unchanged=original===JSON.stringify(e);
      const bounds=ops.moveCells(e,ref,0,5);
      e.content.merges=[{rowKey:'r2',columnKey:'c1',rowSpan:1,colSpan:2}];const merged=ops.moveCells(e,ref,0,3);
      delete e.content.merges;e.style.rowStyles={r3:{background:'#ABCDEF'}};e.style.bodyBackground=null;
      const transparent=ops.moveCells(e,ref,1,0);
      return {moved,unchanged,bounds,merged,transparent};
    }""",before)
    assert result['unchanged']
    moved=table({'slides':[{'elements':[result['moved']['element']]}]})
    assert moved['content']['rows'][1]['cells']['c4']=={'value':1.234567891,'bindingId':None,'formula':'=A1+1'}
    style=moved['style']['cellStyles']['r2']['c4'];assert style['bold'] is True and style['background']=='#ABCDEF'
    assert style['format']=={'kind':'number','decimals':6,'currency':None}
    for key in ('bounds','merged','transparent'):assert result[key]['ok'] is False
    # This probes opaque payload preservation only, not unsupported formula persistence/evaluation.
    assert save(page,pid)['slides']==before['slides']


@pytest.mark.skip(reason="P10-26 (D2) : le scénario change la « date du reporting » (data-input=report-date) et vérifie project.reportingDate ; champ supprimé, ancre = Paris. Voir rapport micro-patch")
def test_integration_mixed_presentation_grid_catalog_search_dates_context(p6app):
    page,pid,_=p6app;navigation_objects(page,pid)
    page.evaluate("""async id=>{
      const p=await(await fetch('/api/projets/'+id)).json();
      p.slides[0].elements[0].bindings[1].dateRule={kind:'report',reference:'2026-08-31'};
      const r=await fetch('/api/projets/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,base:p.trame.revision,auteur:'Test'})});
      if(!r.ok)throw Error(await r.text());
    }""",pid)
    page.reload();page.wait_for_selector('.dm-workspace-slide');before=save(page,pid)
    assets=page.locator('script[src],link[rel=stylesheet][href]').evaluate_all("els=>els.map(e=>e.src||e.href).filter(x=>x.includes('/static/'))")
    assert assets and all('v=' + VERSION_STATIQUE in url for url in assets)   # version courante (31 au batch 02), comme test_p5_cohabitation
    sidebar(page);grid(page,1,2).click(modifiers=['Control']);grid(page,1,3).click(modifiers=['Control'])
    assert page.locator('.dm-tdp-linked-card').count()==3
    capture(page,'integration-trois-cartes')
    grid(page,1,1).click();page.locator('[data-act=link]').click();page.wait_for_selector('.dm-tdp-universe')
    query=page.locator('[data-input=catalog-search]');query.fill('ZZF04');query.press('Enter')
    page.locator('tr[data-series]').click()
    assert page.locator('.dm-tdp-results .dm-tdp-refresh-date').evaluate("e=>getComputedStyle(e).borderTopStyle")=='solid'
    page.get_by_role('button',name='Choisir les dates',exact=False).click()
    date=page.locator('[data-input=report-date]');date.fill('2026-08-28');date.press('Tab')
    page.locator('[data-input=confirm-replace]').check()
    page.wait_for_function("document.querySelector('[data-result]').textContent.includes('408,28')")
    page.locator('[data-act=preview]').click();assert page.locator('.dm-workspace-el--apercu').count()==1
    capture(page,'integration-dates-reporting-mixte')
    page.locator('[data-act=apply]').click();page.wait_for_selector('.dm-tdp[data-step=grid]')
    after=save(page,pid);a=table(after);b=table(before)
    assert after['reportingDate']=='2026-08-28'
    assert a['content']['rows'][0]['cells']['c1']['value']==408.28
    assert a['content']['rows'][0]['cells']['c3']['value']==308.28
    assert a['bindings'][0]['seriesId']=='fixture_fonds|ZZF04 XX|NAV'
    assert a['bindings'][0]['observation']=={'requested':'2026-08-28','observed':'2026-08-28'}
    assert a['content']['rows'][0]['cells']['c2']==b['content']['rows'][0]['cells']['c2']
    assert a['bindings'][1]==b['bindings'][1]
    assert a['style']==b['style'];assert a['layout']==b['layout']
    assert a['content']['rows'][1:]==b['content']['rows'][1:]
    assert a['content']['rows'][0]['cells']['c4']==b['content']['rows'][0]['cells']['c4']
    assert after['slides'][0]['elements'][1:]==before['slides'][0]['elements'][1:]
    assert projets.erreurs(after)==[]
    page.locator('[data-ref=btnUndo]').click();undone=save(page,pid);assert undone['slides']==before['slides'];assert undone['reportingDate']==before['reportingDate']
    page.locator('[data-ref=btnRedo]').click();assert save(page,pid)['slides']==after['slides']
    cell(page,1,1).click();page.locator('.dm-workspace-ribbon').get_by_role('button',name='Données',exact=True).click()
    object_node(page,'linked-chart').click();assert page.locator('.dm-cdp .dm-tdp-title').input_value()=='Graphique lie'
    page.get_by_role('button',name='Mode sombre',exact=True).click();capture(page,'integration-graphique-sombre')
    page.reload();page.wait_for_selector('.dm-workspace-slide');assert save(page,pid)['slides']==after['slides']


def test_p601_individual_cards_and_unlink_confirmation(p6app):
    page,pid,before=p6app;sidebar(page)
    assert page.locator('.dm-tdp-linked-card').count()==1
    assert page.locator('textarea[data-dm-ident=description]').count()==0
    assert page.get_by_role('button',name='Actualiser les données liées',exact=True).is_visible()
    grid(page,1,2).click(modifiers=['Control']);grid(page,1,3).click(modifiers=['Control'])
    assert page.locator('.dm-tdp-linked-card').count()==3
    assert page.locator('.dm-tdp-linked-card button').count()==12
    capture(page,'P6-01-trois-cartes')
    card=page.locator('.dm-tdp-linked-card[data-linked-cell="r1|c2"]')
    card.get_by_role('button',name='Délier',exact=True).click()
    page.locator('.dm-tdp-confirm [data-act=no-unlink]').click()
    assert save(page,pid)['slides']==before['slides']
    sidebar(page);grid(page,1,2).click(modifiers=['Control']);grid(page,1,3).click(modifiers=['Control'])
    page.locator('.dm-tdp-linked-card[data-linked-cell="r1|c2"]').get_by_role('button',name='Délier',exact=True).click()
    page.locator('.dm-tdp-confirm [data-act=unlink]').click()
    after=save(page,pid);expected=copy.deepcopy(before)
    b=table(expected)['bindings'][1];b['seriesId']=None;b['universeId']=None;del b['dateRule'];del b['observation']
    assert after['slides']==expected['slides']
    page.locator('[data-ref=btnUndo]').click();assert save(page,pid)['slides']==before['slides']
    page.locator('[data-ref=btnRedo]').click();assert save(page,pid)['slides']==after['slides']
    page.reload();page.wait_for_selector('.dm-workspace-slide');assert save(page,pid)['slides']==after['slides']


def test_p601_card_delete_only_its_target_and_bulk_only_linked(p6app):
    page,pid,before=p6app;sidebar(page)
    grid(page,1,2).click(modifiers=['Control']);grid(page,1,3).click(modifiers=['Control'])
    def erase_card():
        page.locator('.dm-tdp-linked-card[data-linked-cell="r1|c2"] [data-act=card-delete]').click()
        return page.get_by_role('dialog',name='Supprimer les cellules liées ?',exact=True)
    dialog=erase_card();dialog.get_by_role('button',name='Annuler',exact=True).click();dialog.wait_for(state='detached')
    assert page.request.get(page.url.split('/projets/')[0]+'/api/projets/'+pid).json()==before
    erase_card().get_by_role('button',name='Supprimer',exact=True).click()
    after=save(page,pid);expected=copy.deepcopy(before)
    table(expected)['content']['rows'][0]['cells']['c2']={'value':'','bindingId':None}
    table(expected)['bindings'].pop(1)
    assert after['slides']==expected['slides']
    page.locator('[data-ref=btnUndo]').click();assert save(page,pid)['slides']==before['slides']
    sidebar(page)
    for c in (2,3,4):grid(page,1,c).click(modifiers=['Control'])
    page.locator('[data-act=delete-linked]').click()
    page.get_by_role('dialog',name='Supprimer les cellules liées ?',exact=True).get_by_role('button',name='Supprimer',exact=True).click()
    after=save(page,pid);expected=copy.deepcopy(before)
    for c in ('c1','c2','c3'):table(expected)['content']['rows'][0]['cells'][c]={'value':'','bindingId':None}
    table(expected)['bindings']=[]
    assert after['slides']==expected['slides']
    page.reload();page.wait_for_selector('.dm-workspace-slide');assert save(page,pid)['slides']==after['slides']


@pytest.mark.parametrize('gesture',['keyboard','context'])
def test_p601_confirmed_delete_is_atomic_and_reversible(p6app,gesture):
    page,pid,before=p6app
    cell(page,1,1).click();cell(page,1,2).click(modifiers=['Control']);cell(page,1,3).click(modifiers=['Control'])
    def erase():
        if gesture=='keyboard':page.keyboard.press('Delete')
        else:
            cell(page,1,2).click(button='right')
            page.get_by_role('menuitem',name='Lignes et colonnes',exact=True).hover()   # P10-20 : sous-menu des cellules
            page.locator('.dm-workspace-menu__label').filter(has_text=re.compile('^Supprimer les cellules sélectionnées$')).click()
        return page.get_by_role('dialog',name='Supprimer les cellules liées ?',exact=True)
    dialog=erase();dialog.get_by_role('button',name='Annuler',exact=True).click()
    dialog.wait_for(state='detached')  # Existing modal has an exit animation; wait for its actual closure.
    assert page.request.get(page.url.split('/projets/')[0]+'/api/projets/'+pid).json()==before
    dialog=erase();dialog.get_by_role('button',name='Supprimer',exact=True).click()
    after=save(page,pid);expected=copy.deepcopy(before);t=table(expected)
    for c in ('c1','c2','c3'):t['content']['rows'][0]['cells'][c]={'value':'','bindingId':None}
    t['bindings']=[]
    assert after['slides']==expected['slides']
    assert projets.erreurs(after)==[]
    page.locator('[data-ref=btnUndo]').click();assert save(page,pid)['slides']==before['slides']
    page.locator('[data-ref=btnRedo]').click();assert save(page,pid)['slides']==after['slides']
    page.reload();page.wait_for_selector('.dm-workspace-slide');assert save(page,pid)['slides']==after['slides']


@pytest.mark.parametrize('surface',['workspace','sidebar'])
def test_p601_ctrl_drag_moves_sparse_overlap_and_refuses_occupied(p6app,surface):
    page,pid,before=p6app
    def select(cols):
        if surface=='sidebar':sidebar(page)
        target=grid if surface=='sidebar' else cell
        target(page,1,cols[0]).click()
        for c in cols[1:]:target(page,1,c).click(modifiers=['Control'])
        return target
    def drag(target,r,c):
        source=target(page,1,1).bounding_box();dest=target(page,r,c).bounding_box()
        page.keyboard.down('Control');page.mouse.move(source['x']+source['width']/2,source['y']+source['height']/2)
        page.mouse.down();page.mouse.move(dest['x']+dest['width']/2,dest['y']+dest['height']/2,steps=10);page.mouse.up();page.keyboard.up('Control')
    target=select([1,3]);drag(target,2,1)
    sparse=save(page,pid);b=table(before);t=table(sparse)
    for c in ('c1','c3'):
        assert t['content']['rows'][1]['cells'][c]==b['content']['rows'][0]['cells'][c]
        assert t['content']['rows'][0]['cells'][c]=={'value':None,'bindingId':None}
        assert t['style']['cellStyles']['r2'][c]['format']==b['style']['cellStyles']['r1'][c]['format']
    assert t['bindings']==b['bindings'];assert t['content']['rows'][2]==b['content']['rows'][2]
    page.locator('[data-ref=btnUndo]').click();assert save(page,pid)['slides']==before['slides']
    target=select([1,2,3]);drag(target,1,2)
    overlap=save(page,pid);t=table(overlap)
    for src,dst in (('c1','c2'),('c2','c3'),('c3','c4')):assert t['content']['rows'][0]['cells'][dst]==b['content']['rows'][0]['cells'][src]
    assert t['content']['rows'][0]['cells']['c1']=={'value':None,'bindingId':None}
    assert projets.erreurs(overlap)==[]
    page.locator('[data-ref=btnUndo]').click();assert save(page,pid)['slides']==before['slides']
    target=select([1,3]);drag(target,1,2)
    assert page.get_by_text('Destination occupée',exact=True).is_visible()
    assert save(page,pid)['slides']==before['slides']
    page.locator('[data-ref=btnRedo]').click();assert save(page,pid)['slides']==overlap['slides']
    page.reload();page.wait_for_selector('.dm-workspace-slide');assert save(page,pid)['slides']==overlap['slides']
