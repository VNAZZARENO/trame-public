"""P11-13 : scénario illustré Taux → Changes, géométrie fixe, données synthétiques."""
import copy
import io
import json
import os
from pathlib import Path
import zipfile

import pytest
from playwright.sync_api import expect

from test_p5_batch3_clipboard import app, save, cell, copy_range, paste_current  # noqa: F401
from test_p7_collage_special import trame, special, formula, setup, PUT  # noqa: F401
from test_calc_mode import calc

ROOT=Path(__file__).resolve().parents[2]
FOLDER=Path(os.environ.get('TRAME_P11_13_DIR','docs/verification/p11_13'))
FOLDER.mkdir(parents=True,exist_ok=True)


def project(page):
    return page.evaluate('() => TrameAtelier.courant().getProject()')


def hooks(page):
    page.evaluate("""() => {
      window.__pasteEvents=[];window.__copyEvents=[];
      document.addEventListener('paste',e=>__pasteEvents.push({trusted:e.isTrusted}),true);
      document.addEventListener('copy',e=>__copyEvents.push({trusted:e.isTrusted,html:e.clipboardData.getData('text/html')}));
    }""")


def reload(page):
    page.reload();page.wait_for_selector('.dm-workspace-slide');hooks(page)


def dimensions(page,eid):
    return page.locator(f'.dm-workspace-slide [data-dm-element-id="{eid}"]').evaluate("""e => {
      const ws=TrameAtelier.courant(), p=ws.getProject(),s=p.slides.find(s=>s.slideId===ws.getSelection().slideId),
        z=DeckMaker.utils.slideSize(p,s),scale=e.closest('.dm-workspace-slide').getBoundingClientRect().width/z.widthPt;
      return {frame:{width:e.getBoundingClientRect().width/scale,height:e.getBoundingClientRect().height/scale},
        rows:[...e.querySelectorAll('tbody tr')].map(r=>parseFloat(getComputedStyle(r).height)/scale),
        cols:[...e.querySelectorAll('col')].map(c=>parseFloat(getComputedStyle(c).width)/scale)};
    }""")


def same_dimensions(a,b):
    assert a['frame']==pytest.approx(b['frame'],abs=.02)
    assert a['rows']==pytest.approx(b['rows'],abs=.02)
    assert a['cols']==pytest.approx(b['cols'],abs=.02)


def pasted(page,mode=None):
    # A fresh notification is required: old "collé" notices must never satisfy the wait.
    page.locator('.dm-workspace-toast').evaluate_all('xs=>xs.forEach(x=>x.remove())')
    if mode:special(page,mode)
    else:paste_current(page)
    expect(page.locator('.dm-workspace-toast').last).to_be_visible()
    return page.locator('.dm-workspace-toast__msg').all_inner_texts()


def seeded(app,baseline=False):
    page,pid=app()
    page.add_script_tag(path=str(ROOT/'tests/atelier/fixtures/p11_13_taux_changes.js'))
    page.evaluate("""async id => {
      const U=DeckMaker.utils,p=await(await fetch('api/projets/'+id)).json();
      p.name='Taux vers Changes — synthétique';p.reportingDate='2026-08-31';
      const t=p1113Table(),small=DeckMaker.workspace.tableStructure.create(6,3).element;
      small.elementId='small';small.layout={x:.75,y:.1,width:.24,height:.3,rotation:0};
      small.style.fontSizePt=11;small.style.cellPaddingPt={top:2,right:3,bottom:2,left:3};
      const other=U.duplicateElement(small).element;other.elementId='other';other.layout={x:.1,y:.1,width:.7,height:.5,rotation:0};
      p.slides[0].elements=[t,small];p.slides=[p.slides[0],U.createBlankSlide()];p.slides[1].elements=[other];
      const r=await fetch('api/projets/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({projet:p,auteur:'Test',base:p.trame.revision})});if(!r.ok)throw Error(await r.text());
    }""",pid)
    if baseline:
        for name in ('workspace','table-clipboard'):
            data=(FOLDER/(name+'-avant.js')).read_text(encoding='utf-8')
            page.route('**/'+name+'.js*',lambda route,request,data=data:route.fulfill(body=data,content_type='application/javascript'))
    reload(page)
    excel=[]
    page.on('request',lambda r:excel.append(r.url) if '/api/excel' in r.url else None)
    return page,pid,excel


def outside(before,after,start,nr,nc):
    assert before['layout']==after['layout']
    assert before['style'].get('rowStyles')==after['style'].get('rowStyles')
    assert before['style']['columnStyles']==after['style']['columnStyles']
    assert before['content']['columns']==after['content']['columns']
    assert len(before['content']['rows'])==len(after['content']['rows'])
    for r,row in enumerate(before['content']['rows']):
        for c,col in enumerate(before['content']['columns']):
            if start[0]<=r<start[0]+nr and start[1]<=c<start[1]+nc:continue
            rk,ck=row['rowKey'],col['columnKey']
            assert row['cells'][ck]==after['content']['rows'][r]['cells'][ck]
            assert before['style'].get('cellStyles',{}).get(rk,{}).get(ck)==after['style'].get('cellStyles',{}).get(rk,{}).get(ck)


def test_defaut_original_taux_changes(app):
    page,pid,excel=seeded(app,baseline=True)
    before=project(page)
    copy_range(page,'taux-changes','r7','c3','r10','c5')
    cell(page,'taux-changes','r13','c3').click()
    notices=pasted(page)
    assert any('ne tient pas sans comprimer' in x for x in notices),notices
    assert project(page)==before
    page.screenshot(path=str(FOLDER/'avant-taux-changes-refus.png'),animations='disabled')
    (FOLDER/'reproduction.json').write_text(json.dumps({'notices':notices,'project_unchanged':True},ensure_ascii=False,indent=2),encoding='utf-8')
    assert not excel


@pytest.mark.parametrize('selection',['premiere_cellule','plage_inversee'])
def test_taux_changes_dimensions_historique_exports(app,selection):
    page,pid,excel=seeded(app)
    before=project(page);original=before['slides'][0]['elements'][0];dim=dimensions(page,'taux-changes')
    copy_range(page,'taux-changes','r7','c3','r10','c5')
    if selection=='plage_inversee':
        cell(page,'taux-changes','r16','c5').click();cell(page,'taux-changes','r13','c3').click(modifiers=['Shift'])
    else:cell(page,'taux-changes','r13','c3').click()
    notices=pasted(page);assert any('Plage collée' in x for x in notices),notices
    after=project(page);target=after['slides'][0]['elements'][0]
    outside(original,target,(12,2),4,3);same_dimensions(dim,dimensions(page,'taux-changes'))
    for row in target['content']['rows'][12:16]:assert [row['cells'][c]['value'] for c in ('c3','c4','c5')]==['X']*3
    assert after['slides'][0]['elements'][1:]==before['slides'][0]['elements'][1:]
    page.screenshot(path=str(FOLDER/('apres-'+selection+'.png')),animations='disabled')
    page.keyboard.press('Control+z');assert project(page)['slides']==before['slides']
    page.keyboard.press('Control+y');assert project(page)['slides']==after['slides']
    saved=save(page,pid);reload(page);assert project(page)['slides']==saved['slides'];same_dimensions(dim,dimensions(page,'taux-changes'))
    (FOLDER/('geometrie-'+selection+'.json')).write_text(json.dumps({'before':dim,'after':dimensions(page,'taux-changes'),'notices':notices},ensure_ascii=False,indent=2),encoding='utf-8')
    if selection=='premiere_cellule':
        base=page.url.split('/projets/')[0];body={'revision':saved['trame']['revision'],'confirmations':[]}
        report=page.request.post(base+f'/api/projets/{pid}/export/rapport',data=body);assert report.ok,report.text()
        body['confirmations']=report.json().get('confirmationsRequises') or []
        exports={}
        for fmt in ('pdf','pptx'):
            r=page.request.post(base+f'/api/projets/{pid}/export.{fmt}',data=body,timeout=120000);assert r.ok,r.text()[:300]
            data=r.body();exports[fmt]=len(data);(FOLDER/('taux-changes.'+fmt)).write_bytes(data)
            if fmt=='pdf':
                from pypdf import PdfReader
                assert len(PdfReader(io.BytesIO(data)).pages)==2
            else:
                from pptx import Presentation
                with zipfile.ZipFile(io.BytesIO(data)) as z:assert z.testzip() is None
                prs=Presentation(io.BytesIO(data));assert len(prs.slides)==2
                tables=[s.table for s in prs.slides[0].shapes if s.has_table];assert len(tables)==2
                assert [[tables[0].cell(r,c).text for c in range(2,5)] for r in range(12,16)]==[['X']*3]*4
        (FOLDER/'exports.json').write_text(json.dumps(exports,indent=2),encoding='utf-8')
        (FOLDER/'projet-synthetique.json').write_text(json.dumps(saved,ensure_ascii=False,indent=2),encoding='utf-8')
    assert not excel


def test_modes_cellules_variees_et_entre_slides(app):
    source=[['n/d',12.5,''],[0,-2.5,'FR001']]
    src_style={'cellStyles':{'r1':{'c2':{'fontSizePt':14,'bold':True,'format':{'kind':'percent','decimals':1,'currency':None}}}}}
    page,pid=app([{'rows':2,'cols':3,'values':source,'style':src_style,'layout':{'x':.02,'y':.05,'width':.36,'height':.3,'rotation':0}},
        {'rows':6,'cols':4,'layout':{'x':.5,'y':.05,'width':.48,'height':.65,'rotation':0}},
        {'rows':6,'cols':4,'slide':1,'layout':{'x':.1,'y':.1,'width':.8,'height':.65,'rotation':0}}])
    hooks(page);before=project(page);dest=before['slides'][0]['elements'][1];dim=dimensions(page,'t1')
    copy_range(page,'t0','r1','c1','r2','c3')
    outcomes=[]
    for mode in ('source','dest','values','formulas','formats','transpose'):
        cell(page,'t1','r2','c2').click();notices=pasted(page,mode);assert any('collé' in x for x in notices),notices
        now=project(page)['slides'][0]['elements'][1]
        nr,nc=(3,2) if mode=='transpose' else (2,3)
        outside(dest,now,(1,1),nr,nc);same_dimensions(dim,dimensions(page,'t1'))
        expected=list(map(list,zip(*source))) if mode=='transpose' else source
        for r in range(nr):
            for c in range(nc):
                value=now['content']['rows'][r+1]['cells']['c'+str(c+2)]['value']
                if mode=='formats':assert value==dest['content']['rows'][r+1]['cells']['c'+str(c+2)]['value']
                else:assert value==expected[r][c]
        outcomes.append({'mode':mode,'notices':notices})
        page.keyboard.press('Control+z');assert project(page)['slides']==before['slides']
    page.locator('.dm-workspace-thumb').nth(1).click();dim2=dimensions(page,'t2');old=project(page)['slides'][1]['elements'][0]
    cell(page,'t2','r2','c2').click();assert any('Plage collée' in x for x in pasted(page))
    new=project(page)['slides'][1]['elements'][0];outside(old,new,(1,1),2,3);same_dimensions(dim2,dimensions(page,'t2'))
    saved=save(page,pid);reload(page);assert project(page)['slides']==saved['slides']
    (FOLDER/'modes.json').write_text(json.dumps(outcomes,ensure_ascii=False,indent=2),encoding='utf-8')


def test_refus_apres_recalcul_atomique(app):
    numeric={'kind':'number','decimals':0,'currency':None}
    columns={f'c{i+1}':{'widthRatio':ratio,'align':'left','format':numeric} for i,ratio in enumerate((.75,.125,.125))}
    page,pid=app([{'rows':3,'cols':3,'values':[[1,1,1]]*3,'layout':{'x':.03,'y':.05,'width':.35,'height':.3,'rotation':0}},
        {'rows':3,'cols':3,'values':[[1234567890123456,0,0],[0,0,0],[0,0,0]],'style':{'columnStyles':columns,'fontSizePt':11},
         'layout':{'x':.5,'y':.05,'width':.45,'height':.12,'rotation':0}}])
    hooks(page);calc(page,True);initial=project(page)
    formula(page,'t0','r1','c3','=A1');before=project(page);dim=dimensions(page,'t1')
    copy_range(page,'t0','r1','c3','r1','c3');cell(page,'t1','r1','c2').click()
    # The source cached result is 1 and fits; the destination recalculates to a much wider number.
    source=before['slides'][0]['elements'][0];assert source['content']['rows'][0]['cells']['c3']['value']==1
    notices=pasted(page);assert any('Collage refusé' in x for x in notices),notices
    assert project(page)==before;same_dimensions(dim,dimensions(page,'t1'))
    page.screenshot(path=str(FOLDER/'refus-apres-recalcul.png'),animations='disabled')
    page.keyboard.press('Control+z');assert project(page)['slides']==initial['slides']
    (FOLDER/'refus-recalcul.json').write_text(json.dumps({'notices':notices,'project_unchanged':True,'undo_no_extra_step':True},ensure_ascii=False,indent=2),encoding='utf-8')


def test_refus_liaison_excel_conservee(app):
    page,pid=app([{'rows':2,'cols':2,'values':[['X','X'],['X','X']]},{'rows':4,'cols':4,'layout':{'x':.5,'y':.05,'width':.45,'height':.4,'rotation':0}}])
    page.evaluate("""async id => {
      const p=await(await fetch('api/projets/'+id)).json(),e=p.slides[0].elements[1];
      e.excelLink={automationId:'axl-fixture',name:'Excel fictif',kind:'table',source:{root:'synthetique',path:'Fictif.xlsx',sheet:'Fictif',objectType:'table',objectName:'Fictif',scope:null},keys:{},lastRefresh:null};
      const r=await fetch('api/projets/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,auteur:'Test',base:p.trame.revision})});if(!r.ok)throw Error(await r.text());
    }""",pid)
    reload(page);before=project(page);excel=[];page.on('request',lambda r:excel.append(r.url) if '/api/excel' in r.url else None)
    copy_range(page,'t0','r1','c1','r1','c1');cell(page,'t1','r2','c1').click()
    notices=pasted(page);assert any('Excel' in x or 'classeur' in x for x in notices),notices
    assert project(page)==before;assert not excel


@pytest.mark.parametrize('mode,expr,value',[
    ('source','=A3+$A$2+A$2+$A3',28),
    ('dest','=A3+$A$2+A$2+$A3',28),
    ('formulas','=B3+$A$2+B$2+$A3',30),
])
def test_formules_references_et_styles_synchronises(app,mode,expr,value):
    page,pid=setup(app);hooks(page);calc(page,True)
    formula(page,'t1','r4','c1','=A3+$A$2+A$2+$A3')
    before=project(page);old=before['slides'][0]['elements'][1];dim=dimensions(page,'t1')
    copy_range(page,'t1','r4','c1','r4','c1');cell(page,'t1','r4','c2').click()
    notices=pasted(page,mode);assert any('collé' in x for x in notices),notices
    new=project(page)['slides'][0]['elements'][1];c=new['content']['rows'][3]['cells']['c2']
    assert c['formula']['expr']==expr and c['value']==value
    outside(old,new,(3,1),1,1);same_dimensions(dim,dimensions(page,'t1'))
    after=project(page);page.keyboard.press('Control+z');assert project(page)['slides']==before['slides']
    page.keyboard.press('Control+y');assert project(page)['slides']==after['slides']
    saved=save(page,pid);reload(page);assert project(page)['slides']==saved['slides']


@pytest.mark.parametrize('bordure_compatible',[False,True])
def test_transpose_fusions_bordures_et_refus_mixte_synchronises(app,bordure_compatible):
    # False reproduit le cas initial : un nouveau trait extérieur rétrécit réellement les colonnes CSS.
    # True garde le même trait extérieur préexistant ; la transposition doit réussir sans écart géométrique.
    specs=[{'rows':2,'cols':3,'values':[['M','',5],[1,2,None]],'style':{'cellStyles':{'r1':{'c3':{}}}}},
        {'rows':4,'cols':4,'values':[[0]*4 for _ in range(4)],
         'style':{'cellStyles':{'r4':{'c1':{'borders':{'left':{'widthPt':2,'dash':'solid','color':'#FF0000'}}}}}} if bordure_compatible else {},
         'layout':{'x':.5,'y':.1,'width':.4,'height':.4,'rotation':0}}]
    page,pid=app(specs)
    page.evaluate(PUT,[pid,{'merges':[{'rowKey':'r1','columnKey':'c1','rowSpan':1,'colSpan':2}],
        'c3':{'borders':{'top':{'widthPt':2,'dash':'solid','color':'#FF0000'}}}}])
    reload(page);calc(page,True)
    formula(page,'t1','r1','c3','10');formula(page,'t0','r2','c3','=A2+B2+$C$1')
    before=project(page);old=before['slides'][0]['elements'][1];dim=dimensions(page,'t1')
    copy_range(page,'t0','r1','c1','r2','c3');cell(page,'t1','r1','c1').click()
    notices=pasted(page,'transpose')
    if not bordure_compatible:
        assert any('largeur des colonnes' in x for x in notices),notices
        assert project(page)==before;same_dimensions(dim,dimensions(page,'t1'))
        page.screenshot(path=str(FOLDER/'refus-largeur-bordure.png'),animations='disabled')
        (FOLDER/'refus-largeur-bordure.json').write_text(json.dumps({'notices':notices,'project_unchanged':True,'before':dim,'after':dimensions(page,'t1')},ensure_ascii=False,indent=2),encoding='utf-8')
        return
    assert any('transposée' in x for x in notices),notices
    new=project(page)['slides'][0]['elements'][1];rows=new['content']['rows']
    assert [rows[r]['cells']['c1']['value'] for r in range(3)]==['M','',5]
    assert [rows[r]['cells']['c2']['value'] for r in range(2)]==[1,2]
    assert rows[2]['cells']['c2']['formula']['expr']=='=B1+B2+$C$1'
    assert rows[2]['cells']['c2']['value']==13
    assert new['content']['merges']==[{'rowKey':'r1','columnKey':'c1','rowSpan':2,'colSpan':1}]
    assert new['style']['cellStyles']['r3']['c1']['borders']['left']['widthPt']==2
    outside(old,new,(0,0),3,2);same_dimensions(dim,dimensions(page,'t1'))
    page.keyboard.press('Control+z');assert project(page)['slides']==before['slides']
    formula(page,'t0','r2','c3','=$A2*2');before=project(page)
    copy_range(page,'t0','r1','c1','r2','c3');cell(page,'t1','r1','c1').click()
    notices=pasted(page,'transpose');assert any('référence mixte' in x for x in notices),notices
    assert project(page)==before


def test_valeurs_erreur_calcul_refusees_sans_mutation(app):
    page,pid=setup(app);hooks(page);calc(page,True)
    formula(page,'t0','r2','c3','=1/0');before=project(page)
    copy_range(page,'t0','r2','c3','r2','c3');cell(page,'t1','r2','c3').click()
    notices=pasted(page,'values');assert any('erreur' in x for x in notices),notices
    assert project(page)==before
