"""Essais de variation dans la sidebar : tableaux/textes réels, données SYNTHETIQUES.
Les essais ne sont jamais sauvegardés ou présentés comme performances certifiées.
"""
import pytest
from decimal import Decimal, ROUND_HALF_UP
import json
import os
from pathlib import Path
import re

from playwright.sync_api import expect
from test_p5_batch3_clipboard import app  # noqa: F401
from test_p6_batch02_fx import trame  # noqa: F401 — essais non persistants : serveur en coupure d'urgence (Phase 8 D1)
from test_phase5_sidebar_donnees import ouvrir_sidebar_clic_droit, JOURS, valeur


def project(page, pid):
    return page.request.get(page.url.split('/projets/')[0]+'/api/projets/'+pid).json()


def setup(app):
    page, pid = app([{'rows': 2, 'cols': 3, 'values': [[100, 108.31, None], [100, 110, None]], 'link': True,
                     'layout': {'x': .05, 'y': .08, 'width': .9, 'height': .3, 'rotation': 0}}])
    page.evaluate("""async id=>{
      const p=await(await fetch('api/projets/'+id)).json(), e=DeckMaker.utils.createElement('text');
      e.elementId='trial-text';e.name='Texte FICTIF';e.layout={x:.05,y:.6,width:.9,height:.2,rotation:0};
      e.content.paragraphs=[{runs:[{text:'Valeur fictive : ',style:{}},{text:'\\ufffc',style:{bold:true},
        field:{fieldId:'fld-trial',value:108.31,format:{kind:'number',decimals:2,currency:null},bindingId:'bnd-trial'}}],level:0,list:null}];
      e.content.text=DeckMaker.utils.text.toPlainText(e.content.paragraphs);
      e.bindings=[Object.assign({},p.slides[0].elements[0].bindings[0],{bindingId:'bnd-trial'})];p.slides[0].elements.push(e);
      const r=await fetch('api/projets/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,base:p.trame.revision,auteur:'Test'})});
      if(!r.ok)throw Error('Fixture rejected');
    }""", pid)
    page.reload();page.wait_for_selector('.dm-workspace-slide')
    return page,pid,project(page,pid)


def table_dates(page):
    ouvrir_sidebar_clic_droit(page, 't0')
    page.locator('.dm-tdp-cell[data-cell="r1|c2"]').click()
    page.locator('[data-act=dates]').click()
    page.wait_for_selector('.dm-tdp[data-step=dates]')


def trial(page):
    page.locator('[data-input=return-trial]').check()
    expect(page.locator('[data-return-value]')).to_be_visible(timeout=30000)  # lecture HTTP réelle du faux service


def expected(period, ticker='ZZF01 XX'):
    import datetime as dt
    dates={'1M':dt.date(2026,7,31),'3M':dt.date(2026,5,31),'6M':dt.date(2026,2,28),
           'YTD':dt.date(2025,12,31),'1A':dt.date(2025,8,31)}
    start=max(d for d in JOURS if d<=dates[period]);end=dt.date(2026,8,31)
    ratio=Decimal(str(valeur(ticker,end)))/Decimal(str(valeur(ticker,start)))-1
    points=(ratio*100).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)
    return ('+' if points>0 else '')+str(points).replace('.',',')+' %'


def shown(page):
    return page.locator('[data-return-value]').inner_text().replace('\u00a0',' ').replace('\u202f',' ')


@pytest.mark.skip(reason="P10-26 : l'« essai de variation » (data-input=return-trial) et les choix rapides de l'ancienne étape Dates des TABLEAUX sont remplacés par le Mode Performances du POC n°19. Équivalents : test_p10_26_sidebar_dates_b (aperçu / annulation / Undo-Redo / réponse lente / panne), test_p10_26_modele_dates (week-end, historique insuffisant). Voir rapport micro-patch")
def test_all_horizons_two_bounds_canvas_and_save_are_nonpersistent(app):
    page,pid,before=setup(app);table_dates(page)
    expect(page.locator('[data-preset="1m"]')).to_be_visible()  # raccourci de date d'origine
    trial(page)
    assert page.locator('[data-preset]').count()==0
    for period in ['1M','3M','6M','YTD','1A']:
        page.locator('[data-input=return-period]').select_option(period)
        expect(page.locator('[data-return-value]')).to_have_text(re.compile(re.escape(expected(period)).replace(r'\ ',r'[\s\u00a0\u202f]')))
        assert shown(page)==expected(period)
        assert 'Début demandé' in page.locator('[data-return-results]').inner_text()
        assert 'observée' in page.locator('[data-return-results]').inner_text()
    page.get_by_role('switch',name='Visualiser l’essai sur la slide').click()
    expect(page.locator('.dm-workspace-el--return-trial')).to_have_count(1)
    expect(page.locator('.dm-return-trial-badge')).to_have_text('Essai · non enregistré')
    target=page.locator('.dm-workspace-slide [data-dm-element-id=t0] td[data-dm-row=r1][data-dm-col=c2]')
    assert target.inner_text().replace('\u00a0',' ').replace('\u202f',' ')==expected('1A')
    assert not target.locator('.dm-status-dot').is_visible()
    expect(page.locator('[data-act=apply]')).to_be_disabled()
    page.locator('[data-act=apply]').evaluate('(b)=>b.disabled=false')  # garde applicative, même si le DOM est altéré
    page.locator('[data-act=apply]').dispatch_event('click')
    expect(page.locator('[role=alert]')).to_contain_text('pas enregistrable')
    with page.expect_response(lambda r:r.request.method=='PUT' and '/api/projets/' in r.url):page.keyboard.press('Control+s')
    after=project(page,pid)
    assert after['slides']==before['slides'] and after['reportingDate']==before['reportingDate']
    page.reload()
    expect(page.locator('.dm-workspace-el--return-trial')).to_have_count(0)
    assert project(page,pid)['slides']==before['slides']


@pytest.mark.skip(reason="P10-26 : l'« essai de variation » (data-input=return-trial) et les choix rapides de l'ancienne étape Dates des TABLEAUX sont remplacés par le Mode Performances du POC n°19. Équivalents : test_p10_26_sidebar_dates_b (aperçu / annulation / Undo-Redo / réponse lente / panne), test_p10_26_modele_dates (week-end, historique insuffisant). Voir rapport micro-patch")
def test_same_source_in_table_and_dynamic_text_and_cancel_restores_all(app):
    page,pid,before=setup(app);table_dates(page);trial(page)
    value=shown(page)
    page.get_by_role('switch',name='Visualiser l’essai sur la slide').click()
    page.locator('[data-act=cancel]').click()
    node=page.locator('.dm-workspace-slide [data-dm-element-id=trial-text]')
    node.click();page.get_by_role('button',name='Données',exact=True).click()
    page.wait_for_selector('.dm-tdp[data-context=text]')
    page.locator('[data-act=field-edit]').first.click()
    trial(page)
    assert shown(page)==value
    page.get_by_role('switch',name='Visualiser l’essai sur la slide').click()
    assert value in node.inner_text().replace('\u00a0',' ').replace('\u202f',' ')
    expect(node.locator('.dm-return-trial-badge')).to_have_count(1)
    if os.environ.get('TRAME_B03_AUDIT_DIR'):
        out=Path(os.environ['TRAME_B03_AUDIT_DIR'])/'captures';out.mkdir(parents=True,exist_ok=True)
        page.screenshot(path=str(out/'essai-texte-synthetique.png'))
    page.locator('[data-act=cancel]').click()
    expect(node).to_contain_text('108,31')
    assert project(page,pid)==before


@pytest.mark.skip(reason="P10-26 : l'« essai de variation » (data-input=return-trial) et les choix rapides de l'ancienne étape Dates des TABLEAUX sont remplacés par le Mode Performances du POC n°19. Équivalents : test_p10_26_sidebar_dates_b (aperçu / annulation / Undo-Redo / réponse lente / panne), test_p10_26_modele_dates (week-end, historique insuffisant). Voir rapport micro-patch")
def test_replacing_the_source_preview_off_and_close_do_not_persist(app):
    page,pid,before=setup(app);table_dates(page);trial(page)
    page.get_by_role('switch',name='Visualiser l’essai sur la slide').click()
    page.get_by_role('switch',name='Visualiser l’essai sur la slide').click()
    expect(page.locator('.dm-return-trial-badge')).to_have_count(0)
    page.locator('[data-act=cancel]').click()
    page.locator('[data-act=link]').click()
    search=page.locator('[data-input=catalog-search]');search.fill('ZZF02 XX');search.press('Enter')
    page.locator('tr[data-series]').filter(has_text='ZZF02 XX').click()
    page.locator('[data-act=next]').last.click()
    trial(page)
    assert shown(page)==expected('1M','ZZF02 XX') and shown(page)!=expected('1M')
    page.get_by_role('switch',name='Visualiser l’essai sur la slide').click()
    expect(page.locator('.dm-return-trial-badge')).to_have_count(1)
    page.locator('[data-act=close]').click()
    expect(page.locator('.dm-return-trial-badge')).to_have_count(0)
    assert project(page,pid)==before


@pytest.mark.skip(reason="P10-26 : l'« essai de variation » (data-input=return-trial) et les choix rapides de l'ancienne étape Dates des TABLEAUX sont remplacés par le Mode Performances du POC n°19. Équivalents : test_p10_26_sidebar_dates_b (aperçu / annulation / Undo-Redo / réponse lente / panne), test_p10_26_modele_dates (week-end, historique insuffisant). Voir rapport micro-patch")
def test_concurrent_reads_period_change_and_source_failure_never_leave_old_preview(app):
    page,pid,before=setup(app);table_dates(page);trial(page)
    page.get_by_role('switch',name='Visualiser l’essai sur la slide').click()
    routes=[]
    page.route('**/api/donnees/points?**',lambda route:routes.append(route))
    page.locator('[data-act=return-refresh]').click()
    page.wait_for_function("document.querySelector('[data-return-results]').textContent.includes('Lecture en cours')")
    expect(page.locator('.dm-workspace-el--return-trial')).to_have_count(0)
    assert len(routes)==1
    page.locator('[data-input=return-period]').select_option('YTD')
    page.locator('[data-act=return-refresh]').click()
    page.wait_for_timeout(100)
    assert len(routes)==2
    sid='fixture_fonds|ZZF01 XX|NAV'
    routes[1].fulfill(json={'seriesId':sid,'points':[{'date':'2025-12-31','value':100},{'date':'2026-08-31','value':120}]})
    expect(page.locator('[data-return-value]')).to_have_text(re.compile(r'\+20,00\s%'))
    routes[0].fulfill(json={'seriesId':sid,'points':[{'date':'2025-12-31','value':100},{'date':'2026-08-31','value':105}]})
    page.wait_for_timeout(100)
    assert shown(page)=='+20,00 %'
    page.locator('[data-act=return-refresh]').click();page.wait_for_timeout(100)
    routes[2].fulfill(status=502,json={'detail':'Panne FICTIVE'})
    expect(page.locator('[data-return-results]')).to_contain_text('indisponible')
    expect(page.locator('.dm-workspace-el--return-trial')).to_have_count(0)
    assert project(page,pid)==before


@pytest.mark.skip(reason="P10-26 : l'« essai de variation » (data-input=return-trial) et les choix rapides de l'ancienne étape Dates des TABLEAUX sont remplacés par le Mode Performances du POC n°19. Équivalents : test_p10_26_sidebar_dates_b (aperçu / annulation / Undo-Redo / réponse lente / panne), test_p10_26_modele_dates (week-end, historique insuffisant). Voir rapport micro-patch")
def test_missing_history_weekend_and_report_draft_not_saved(app):
    page,pid,before=setup(app);table_dates(page);trial(page)
    page.locator('[data-input=return-report]').fill('2025-01-05');page.locator('[data-input=return-report]').press('Tab')
    page.locator('[data-input=return-period]').select_option('1A')
    expect(page.locator('[data-return-results]')).to_contain_text('Aucune observation')
    assert page.locator('[data-return-value]').count()==0
    page.locator('[data-input=return-report]').fill('2026-08-30');page.locator('[data-input=return-report]').press('Tab')
    page.locator('[data-input=return-period]').select_option('1M')
    expect(page.locator('[data-return-results]')).to_contain_text('28/08/2026')
    assert '31/08/2026' not in page.locator('[data-return-results]').inner_text()
    page.locator('[data-act=cancel]').click()
    assert project(page,pid)==before
