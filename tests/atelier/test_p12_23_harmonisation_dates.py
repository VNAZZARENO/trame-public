"""P12-23: real Workspace, synthetic DataLoader only."""
import os
import json
import tempfile
from pathlib import Path
import pytest
from playwright.sync_api import expect
from test_p9_06_sidebar_graphiques import app, ouvrir_donnees, sidebar
from test_phase5_sidebar_donnees import trame
from test_p9_07_cloture_d2_d4 import ouvrir_dates
from test_p9_07_catalogue_dates_graphiques import enregistrer, graphique, projet
from test_p10_25_sidebar_dates_graphiques import attendre, ds, valider

NAMES = ['Courbes', 'Colonnes', 'Barres', 'Aires', 'Secteurs', 'Anneau', 'Nuage', 'Combin\u00e9']
OUT = Path(os.environ.get('P12_23_OUT', str(Path(tempfile.gettempdir()) / 'trame-p12-23')))
BASE = os.environ.get('P12_23_BASE') == '1'

def seed(page, pid, eid, pie):
    page.evaluate("""async ([pid,eid,pie]) => {
      const p=await (await fetch('api/projets/'+pid)).json(), e=p.slides[0].elements.find(e=>e.elementId===eid);
      e.bindings.forEach((b,i)=>Object.assign(b,{seriesId:'fixture_fonds|ZZF0'+(i+1)+' XX|NAV', universeId:'fixture_fonds', dateRule:pie?{kind:'report'}:{kind:'offset',n:1,unit:'years'}}));
      const r=await fetch('api/projets/'+pid,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,auteur:'Test',base:p.trame.revision})});
      if(!r.ok) throw Error(await r.text());
    }""", [pid,eid,pie])
    if BASE:
        for name in ['chart-data-panel.js','table-dates-step.js']:
            page.route('**/static/js/atelier/'+name+'*', lambda route, request, name=name: route.fulfill(path=str(OUT/'base'/name), content_type='application/javascript'))
    page.reload()
    page.wait_for_selector(f'[data-dm-element-id="{eid}"]')

def shots(page, name):
    folder=OUT/('avant' if BASE else 'apres'); folder.mkdir(parents=True,exist_ok=True)
    for theme in ['light','dark']:
        page.evaluate('t=>document.documentElement.setAttribute("data-theme",t)',theme)
        page.screenshot(path=str(folder/f'{name}-{theme}.png'))
        if not BASE:
            page.set_viewport_size({'width':1600,'height':1200})
            page.screenshot(path=str(folder/f'{name}-{theme}-1200.png'))
            page.set_viewport_size({'width':1600,'height':950})

@pytest.mark.parametrize('name',NAMES)
def test_dates_preview_validation_refresh_persistence_history(app,name):
    page,pid,ids=app(); eid=ids[name]; pie=name in ['Secteurs','Anneau']
    seed(page,pid,eid,pie)
    before=graphique(projet(page,pid),eid)
    ouvrir_dates(page,eid)
    if BASE:
        if name in ['Secteurs','Anneau','Nuage']:
            page.wait_for_function("!document.querySelector('.dm-cdp [data-act=apply]').disabled")
        else: attendre(page)
        shots(page,name)
        return
    attendre(page)
    assert ds(page,'scope').is_visible()
    assert not sidebar(page).locator('[data-row-mode]').count()
    if pie:
        assert ds(page,'perf').is_hidden()
        assert not ds(page,'frequency').count()
        assert not sidebar(page).locator('[data-ds-preset=all]').count()
    elif name=='Nuage':
        assert ds(page,'frequency').is_hidden()
    shots(page,name)
    # No implicit conversion of saved rules when explicitly validating unchanged dates.
    valider(page)
    saved=graphique(enregistrer(page,pid),eid)
    assert [b['dateRule'] for b in saved['bindings']]==[b['dateRule'] for b in before['bindings']]
    ouvrir_dates(page,eid); attendre(page)
    sidebar(page).locator('[data-ds-preset="1m"]').click(); attendre(page)
    sidebar(page).locator('[data-act=preview]').click()
    assert sidebar(page).locator('[data-act=preview]').get_attribute('aria-checked')=='true'
    # Preview is reversible and does not persist until validation.
    assert graphique(projet(page,pid),eid)==saved
    shots(page,name+'-preview')
    sidebar(page).locator('[data-act=preview]').click()
    valider(page)
    page.locator('[data-ref=btnUndo]').click()
    assert graphique(enregistrer(page,pid),eid)==saved
    page.locator('[data-ref=btnRedo]').click()
    changed=graphique(enregistrer(page,pid),eid)
    (OUT/'results').mkdir(exist_ok=True)
    (OUT/'results'/f'{name}.json').write_text(json.dumps(changed,ensure_ascii=False,indent=2),encoding='utf-8')
    for b in changed['bindings']:
        assert b['dateRule']=={'kind':'offset','n':1,'unit':'months'}
    if pie:
        assert [x['value'] for x in changed['content']['slices']]==[107.31,207.31,307.31][:len(changed['content']['slices'])]
    if not pie:
        for series in changed['content']['series']:
            yb=next(b for b in changed['bindings'] if b['bindingId']==series['bindingId'])
            rank=int(yb['seriesId'].split('|')[1][3:5])
            assert [pt['y'] for pt in series['cachedPoints']]==[100*rank+7.31,100*rank+8.31]
            assert [pt.get('date',pt['x']) for pt in series['cachedPoints']]==['2026-07-31','2026-08-31']
    page.reload(); page.wait_for_selector(f'[data-dm-element-id="{eid}"]')
    ouvrir_dates(page,eid); attendre(page)
    valider(page)
    assert graphique(enregistrer(page,pid),eid)==changed
    # Fixed date/period and invalid input cannot validate.
    ouvrir_dates(page,eid); attendre(page)
    ds(page,'fixed').click()
    sidebar(page).locator('[data-ds-preset=custom]').click()
    sidebar(page).locator('[data-ds-date=fixedStart]').fill('2026-07-31')
    sidebar(page).locator('[data-ds-date=fixedStart]').dispatch_event('change')
    if not pie:
        sidebar(page).locator('[data-ds-date=fixedEnd]').fill('2026-08-31')
        sidebar(page).locator('[data-ds-date=fixedEnd]').dispatch_event('change')
    attendre(page)
    valider(page)
    fixed=graphique(enregistrer(page,pid),eid)
    assert all(b['dateRule']['kind']=='fixed' for b in fixed['bindings'])
    ouvrir_dates(page,eid); attendre(page)
    sidebar(page).locator('[data-ds-date=fixedStart]').fill('2099-01-01')
    sidebar(page).locator('[data-ds-date=fixedStart]').dispatch_event('change')
    expect(sidebar(page).locator('[data-act=apply]')).to_be_disabled()



def test_parts_individual_latest_and_scatter_x_only(app):
    page,pid,ids=app(); eid=ids['Secteurs']; seed(page,pid,eid,True)
    ouvrir_dates(page,eid); attendre(page)
    scope=ds(page,'scope'); key=scope.locator('option').nth(1).get_attribute('value')
    scope.select_option(key)
    sidebar(page).locator('[data-ds-preset="1m"]').click(); attendre(page)
    scope.select_option('all')
    sidebar(page).locator('[data-ds-preset=latest]').click(); attendre(page)
    valider(page)
    chart=graphique(enregistrer(page,pid),eid)
    assert [x['value'] for x in chart['content']['slices']]==[107.31,208.31,308.31]
    assert [b['dateRule']['kind'] for b in chart['bindings']]==['offset','latest','latest']
    eid=ids['Nuage']; seed(page,pid,eid,False)
    page.evaluate("""async ([pid,eid])=>{const p=await(await fetch('api/projets/'+pid)).json(),e=p.slides[0].elements.find(e=>e.elementId===eid); const y=e.bindings.find(b=>b.bindingId===e.content.series[0].bindingId); delete y.seriesId; delete y.universeId; delete y.dateRule;
      const r=await fetch('api/projets/'+pid,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,auteur:'Test',base:p.trame.revision})});if(!r.ok)throw Error(await r.text());}""",[pid,eid])
    page.reload(); page.wait_for_selector(f'[data-dm-element-id="{eid}"]')
    before=graphique(projet(page,pid),eid)
    ouvrir_dates(page,eid,1); attendre(page)
    assert 'points du nuage' in ds(page,'warn').inner_text()
    valider(page)
    after=graphique(enregistrer(page,pid),eid)
    assert after['content']['series'][0]['cachedPoints']==before['content']['series'][0]['cachedPoints']

    # Historical fixed end remains byte-for-byte unchanged on explicit validation.
    seed(page,pid,eid,False)
    page.evaluate("""async ([pid,eid])=>{const p=await(await fetch('api/projets/'+pid)).json(),e=p.slides[0].elements.find(e=>e.elementId===eid);e.bindings.forEach(b=>b.dateRule={kind:'offset',n:3,unit:'months',reference:'2026-06-30'});
      const r=await fetch('api/projets/'+pid,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,auteur:'Test',base:p.trame.revision})});if(!r.ok)throw Error(await r.text());}""",[pid,eid])
    page.reload(); page.wait_for_selector(f'[data-dm-element-id="{eid}"]')
    ouvrir_dates(page,eid); attendre(page); valider(page)
    historical=graphique(enregistrer(page,pid),eid)
    assert all(b['dateRule']=={'kind':'offset','n':3,'unit':'months','reference':'2026-06-30'} for b in historical['bindings'])
