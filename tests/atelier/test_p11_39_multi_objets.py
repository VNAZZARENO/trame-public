"""P11-39 : presse-papiers réel, objets synthétiques, aucune lecture Excel/production."""
import copy
import io
import json
import os
from pathlib import Path
import re
import zipfile

import pytest
from playwright.sync_api import expect

from test_p5_batch3_clipboard import app, save  # noqa: F401
from test_p7_collage_special import trame, formula  # noqa: F401
from test_calc_mode import calc
from test_selection_alignement import organiser

FOLDER = Path(os.environ.get("TRAME_P11_39_DIR", "docs/verification/p11_39"))
IDS = ["a", "b", "connector", "table", "chart", "text", "image"]
SETUP = r"""async id => {
  const U=DeckMaker.utils, R=DeckMaker.workspace.render, p=await(await fetch('api/projets/'+id)).json();
  p.name='P11-39 — objets synthétiques'; p.reportingDate='2026-08-31';
  const make=(kind,id,x,y,w,h,rotation=0)=>Object.assign(U.createElement(kind),
    {elementId:id,name:id,layout:{x,y,width:w,height:h,rotation}});
  const a=make('shape','a',.05,.08,.12,.12,12), b=make('shape','b',.27,.08,.12,.12,-8);
  const connector=make('shape','connector',.17,.14,.1,.02);
  connector.content={shapeType:'connector',connector:{route:'straight',
    start:{elementId:'a',site:'right',exit:'right',x:0,y:0},end:{elementId:'b',site:'left',exit:'left',x:1,y:1}}};
  connector.style={fill:null,stroke:'#24528F',strokeWidthPt:1};
  R.setSlideSize(U.slideSize(p,p.slides[0]));
  R.connectors.place(connector,R.connectors.anchor(a,'right').point,R.connectors.anchor(b,'left').point);
  [a,b,connector].forEach(e=>{e.groupId='grp-source';e.groupName='Groupe synthétique';});
  const table=make('table','table',.05,.35,.4,.3);
  table.content.rows[0].cells.c1={value:108.31,bindingId:'bind-nav'};
  table.content.rows[1].cells.c1={value:7,bindingId:null};
  table.bindings=[{bindingId:'bind-nav',role:'cell',label:'NAV synthétique',seriesId:'fixture_fonds|ZZF01 XX|NAV',
    universeId:'fixture_fonds',dateRule:{kind:'report'}}];
  table.style.cellStyles={r2:{c2:{bold:true,color:'#123456',background:'#FFF2CC'}}};
  const chart=make('chart','chart',.52,.05,.4,.33,5);
  chart.excelLink={automationId:'axl-source',name:'Graphique fictif',kind:'chart',
    source:{root:'synthetique',path:'Fictif.xlsx',sheet:'Fictif',objectType:'chart',objectName:'Graphique',scope:null},keys:{},lastRefresh:null};
  const text=make('text','text',.52,.5,.4,.1,-5);text.style.color='#123456';
  text.content=U.createElement('text',{content:{text:'Texte synthétique'}}).content;
  const image=make('image','image',.55,.72,.14,.14,18);
  image.content={src:'data:image/svg+xml;base64,'+btoa('<svg xmlns="http://www.w3.org/2000/svg" width="80" height="50"><rect width="80" height="50" fill="#24528f"/></svg>'),alt:'Image synthétique',fileName:'synth.svg'};
  p.slides[0].elements=[a,b,connector,table,chart,text,image];
  p.slides=[p.slides[0],U.createBlankSlide()];
  const valid=U.validateProject(p);if(!valid.ok)throw Error(JSON.stringify(valid.errors));
  const r=await fetch('api/projets/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({projet:p,auteur:'Test',base:p.trame.revision})});if(!r.ok)throw Error(await r.text());
}"""


def project(page):
    return page.evaluate("() => TrameAtelier.courant().getProject()")


def setup(app, formulas=False):
    page, pid = app()
    page.evaluate(SETUP, pid)
    page.reload()
    page.wait_for_selector('.dm-workspace-slide [data-dm-element-id=table]')
    # Count added notices independently of their automatic expiry.
    page.evaluate("""() => {
      window.__p1139={notices:[]};
      new MutationObserver(ms=>ms.forEach(m=>[...m.addedNodes].forEach(n=>{
        if(n.matches&&n.matches('.dm-workspace-toast'))__p1139.notices.push(n.textContent);
      }))).observe(document.querySelector('.dm-workspace-toasts'),{childList:true});
    }""")
    excel = []
    page.on('request', lambda r: excel.append(r.url) if '/api/excel' in r.url else None)
    if formulas:
        calc(page, True)
        formula(page, 'table', 'r2', 'c2', '=A2+3')
        assert project(page)['slides'][0]['elements'][3]['content']['rows'][1]['cells']['c2']['formula']['expr'] == '=A2+3'
    return page, pid, excel


def select(page, ids=IDS):
    page.locator('.dm-workspace-canvas').click(position={'x':5,'y':5})
    page.evaluate("ids => TrameAtelier.courant().selectElements(ids)", ids)
    page.locator('.dm-workspace-slide [data-dm-element-id="' + ids[-1] + '"]').focus()


def slide(page, index):
    page.locator('.dm-workspace-thumb').nth(index).click()


def operation(page, run, contains):
    page.locator('.dm-workspace-toast').evaluate_all('els => els.forEach(e=>e.remove())')
    page.evaluate('() => __p1139.notices=[]')
    context=page.evaluate("() => ({selection:TrameAtelier.courant().getSelection(),active:document.activeElement.outerHTML.slice(0,600)})")
    (FOLDER/'dernier-contexte-operation.json').write_text(json.dumps(context,ensure_ascii=False,indent=2),encoding='utf-8')
    run()
    expect(page.locator('.dm-workspace-toast')).to_have_count(1)
    page.wait_for_timeout(100)
    notices = page.evaluate('() => __p1139.notices')
    if len(notices) != 1 or contains not in notices[0]:
        diagnostic=page.evaluate("""async () => {
          const items=await navigator.clipboard.read(), html=await(await items[0].getType('text/html')).text();
          const m=html.match(/data-deckmaker-element="([A-Za-z0-9+/=]+)"/);
          if(!m)return {html};
          const packet=JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(m[1]),c=>c.charCodeAt(0))));
          const incoming=packet.group.map(e=>DeckMaker.utils.migrateElement(e,packet.schemaVersion).value);
          const probe={schemaVersion:packet.schemaVersion,projectId:'group-probe',sourceKind:'blank',slides:[{slideId:'group-slide',background:null,elements:incoming}]};
          return {packet,check:DeckMaker.utils.validateProject(probe)};
        }""")
        (FOLDER/'diagnostic-collage.json').write_text(json.dumps(diagnostic,ensure_ascii=False,indent=2),encoding='utf-8')
    assert len(notices) == 1 and contains in notices[0], notices
    return notices[0]


def check_copy(original, copies):
    assert [e['name'] for e in copies] == [e['name'] for e in original]
    remap = {}
    for a, b in zip(original, copies):
        remap[a['elementId']] = b['elementId']
        for x, y in zip(a['bindings'], b['bindings']):
            remap[x['bindingId']] = y['bindingId']
        for key in ('groupId', 'lastGroupId'):
            if a.get(key):
                assert a[key] != b[key]
                assert remap.setdefault(a[key], b[key]) == b[key]
        if a.get('excelLink'):
            remap[a['excelLink']['automationId']] = b['excelLink']['automationId']
    assert all(k != v for k, v in remap.items())
    deltas = set()
    for a, b in zip(original, copies):
        expected = copy.deepcopy(a)
        def mapped(n):
            if isinstance(n, dict):
                return {k: remap.get(v,v) if k in ('elementId','bindingId','sourceBindingId','groupId','lastGroupId','automationId') and isinstance(v,str) else mapped(v) for k,v in n.items()}
            if isinstance(n, list):
                return [mapped(x) for x in n]
            return n
        expected = mapped(expected)
        deltas.add((round(b['layout']['x']-a['layout']['x'],8), round(b['layout']['y']-a['layout']['y'],8)))
        assert all(abs(a['layout'][k]-b['layout'][k]) < 1e-8 for k in ('width','height','rotation'))
        expected['layout'] = b['layout']
        if a['kind']=='table':
            for er, ar in zip(expected['content']['rows'],b['content']['rows']):
                for key, ec in er['cells'].items():
                    if ec.get('formula'):
                        # The calculation signature includes elementId: new identities require a new signature.
                        actual_formula=ar['cells'][key]['formula']
                        assert re.fullmatch(r'v1:[0-9a-f]{8}',actual_formula['signature'])
                        assert actual_formula['signature'] != ec['formula']['signature']
                        ec['formula']['signature']=actual_formula['signature']
        if a['elementId'] == 'connector':
            # Geometry follows the copied anchors; identities must point to the copied shapes.
            for end in ('start','end'):
                assert expected['content']['connector'][end]['elementId'] == b['content']['connector'][end]['elementId']
                expected['content']['connector'][end] = b['content']['connector'][end]
        if expected != b:
            (FOLDER/'diagnostic-copie.json').write_text(json.dumps({'expected':expected,'actual':b},ensure_ascii=False,indent=2),encoding='utf-8')
        assert expected == b, a['name']
    assert len(deltas) == 1


def integrity(page):
    valid = page.evaluate('() => DeckMaker.utils.validateProject(TrameAtelier.courant().getProject())')
    assert valid['ok'], valid
    elements = [e for s in project(page)['slides'] for e in s['elements']]
    for ids in ([e['elementId'] for e in elements],
                [b['bindingId'] for e in elements for b in e['bindings']],
                [e['excelLink']['automationId'] for e in elements if e.get('excelLink')]):
        assert len(ids) == len(set(ids))


def test_defaut_initial_reproduit(app):
    page, pid, excel = setup(app)
    original_js = (FOLDER / 'workspace-avant.js').read_text(encoding='utf-8')
    page.route('**/workspace.js*', lambda r: r.fulfill(body=original_js,content_type='application/javascript'))
    page.reload(); page.wait_for_selector('.dm-workspace-slide [data-dm-element-id=chart]')
    before = project(page)
    select(page, ['chart','text'])
    for _ in range(3):
        page.keyboard.press('Control+x')
    expect(page.locator('.dm-workspace-toast')).to_have_count(3)
    assert all('un seul objet' in x for x in page.locator('.dm-workspace-toast__msg').all_inner_texts())
    assert project(page) == before
    page.screenshot(path=str(FOLDER/'avant-refus-multiple.png'),animations='disabled')
    (FOLDER/'reproduction.json').write_text(json.dumps({'base':'d161bd40875988b308c8956cdb7a5f420c88fc36','operations':3,'notifications':3,'cut_refused':True,'project_unchanged':True}),encoding='utf-8')
    assert not excel


def test_copie_mixte_meme_slide_autre_slide_exports(app):
    page, pid, excel = setup(app, formulas=True)
    before = project(page); originals = before['slides'][0]['elements']
    page.locator('.dm-workspace-canvas').click(position={'x':5,'y':5}); page.keyboard.press('Control+a')
    assert page.evaluate('() => TrameAtelier.courant().getSelection().elementIds.length') == 7
    notices = [operation(page,lambda:page.keyboard.press('Control+c'),'copiés')]
    notices.append(operation(page,lambda:page.keyboard.press('Control+v'),'collés'))
    same = project(page)['slides'][0]['elements']
    assert same[:7] == originals
    check_copy(originals,same[7:]); integrity(page)
    slide(page,1)
    notices.append(operation(page,lambda:page.keyboard.press('Control+v'),'collés'))
    after = project(page)
    check_copy(originals,after['slides'][1]['elements']); integrity(page)
    page.screenshot(path=str(FOLDER/'apres-copie-mixte.png'),animations='disabled')
    page.keyboard.press('Control+z')
    assert project(page)['slides'][0]['elements'] == same and not project(page)['slides'][1]['elements']
    page.keyboard.press('Control+y')
    assert project(page)['slides'] == after['slides']
    saved=save(page,pid); page.reload(); page.wait_for_selector('.dm-workspace-slide [data-dm-element-id]')
    assert project(page)['slides'] == saved['slides']
    (FOLDER/'projet-copie-synthetique.json').write_text(json.dumps(saved,ensure_ascii=False,indent=2),encoding='utf-8')
    # Actual exports from the saved revision; the report supplies its own required confirmations.
    body={'revision':saved['trame']['revision'],'confirmations':[]}
    base=page.url.split('/projets/')[0]
    report=page.request.post(base+f'/api/projets/{pid}/export/rapport',data=body)
    assert report.ok, report.text()
    body['confirmations']=report.json().get('confirmationsRequises') or []
    sizes={}
    for fmt in ('pptx','pdf'):
        response=page.request.post(base+f'/api/projets/{pid}/export.{fmt}',data=body,timeout=120000)
        assert response.ok, response.text()[:300]
        data=response.body(); sizes[fmt]=len(data)
        (FOLDER/f'multi-objets.{fmt}').write_bytes(data)
        if fmt=='pptx':
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                assert z.testzip() is None
                assert len([n for n in z.namelist() if re.fullmatch(r'ppt/slides/slide\d+.xml',n)])==2
                xml=z.read('ppt/slides/slide2.xml').decode()
                assert '<p:grpSp>' in xml and '<a:tbl>' in xml and '<p:pic>' in xml
        else:
            from pypdf import PdfReader
            assert len(PdfReader(io.BytesIO(data)).pages)==2
    (FOLDER/'copie-exports.json').write_text(json.dumps({'notices':notices,'exports_bytes':sizes,'collisions':False,'formulas_preserved':True,'excel_requests':excel},ensure_ascii=False,indent=2),encoding='utf-8')
    assert not excel


def test_coupe_atomique_refus_reprise_undo_f5(app):
    page, pid, excel=setup(app,formulas=True)
    before=project(page); originals=before['slides'][0]['elements']
    select(page)
    notices=[operation(page,lambda:page.keyboard.press('Control+x'),'coupés')]
    assert project(page)==before
    slide(page,1)
    # Deliberate rejection by the existing commit guard, after the paste plan has been prepared.
    page.evaluate("() => {window.__lock1139=DeckMaker.excelAutomation.lockViolation;DeckMaker.excelAutomation.lockViolation=()=> 'Refus synthétique P11-39';}")
    notices.append(operation(page,lambda:page.keyboard.press('Control+v'),'Refus synthétique'))
    assert project(page)==before
    expect(page.locator('[data-ref=btnUndo]')).to_be_enabled()  # only the earlier formula edit
    page.screenshot(path=str(FOLDER/'refus-sans-perte.png'),animations='disabled')
    page.evaluate('() => {DeckMaker.excelAutomation.lockViolation=window.__lock1139;}')
    notices.append(operation(page,lambda:page.keyboard.press('Control+v'),'déplacés'))
    moved=project(page)
    assert not moved['slides'][0]['elements'] and moved['slides'][1]['elements']==originals
    integrity(page)
    page.screenshot(path=str(FOLDER/'apres-coupe-mixte.png'),animations='disabled')
    page.keyboard.press('Control+z')
    assert project(page)['slides']==before['slides']
    page.keyboard.press('Control+y')
    assert project(page)['slides']==moved['slides']
    # A consumed cut packet becomes an ordinary independent copy on its next paste.
    notices.append(operation(page,lambda:page.keyboard.press('Control+v'),'collés'))
    copied=project(page)['slides'][1]['elements']
    assert copied[:7]==originals;check_copy(originals,copied[7:]);integrity(page)
    saved=save(page,pid);page.reload();page.wait_for_selector('.dm-workspace-slide')
    slide(page,1);page.wait_for_selector('.dm-workspace-slide [data-dm-element-id]')
    assert project(page)['slides']==saved['slides']
    (FOLDER/'coupe-atomique.json').write_text(json.dumps({'notices':notices,'rejection_no_loss':True,'move_ids_preserved':True,'undo_redo_f5':True,'excel_requests':excel},ensure_ascii=False,indent=2),encoding='utf-8')
    assert not excel


def menu(page,label):
    win=page.locator('.dm-workspace-menu:not([aria-hidden=true])')
    quick=win.locator('.dm-workspace-menu__quickbtn[aria-label="'+label+'"]')
    if quick.count():quick.click()
    else:win.locator('.dm-workspace-menu__item').filter(has=page.locator('.dm-workspace-menu__label',has_text=re.compile('^'+label+'$'))).click()


@pytest.mark.parametrize('entry',['ribbon','context','internal'])
def test_commandes_et_coupe_meme_slide(app,entry):
    page,pid,excel=setup(app)
    original=project(page)['slides'][0]['elements']
    select(page,['a','image'])  # expands the complete group; mixed grouped and independent objects
    selected=[e for e in original if e['elementId'] in ('a','b','connector','image')]
    if entry=='internal':
        page.evaluate("() => {document.execCommand=()=>false; navigator.clipboard.read=()=>Promise.reject(Error('synthetic clipboard denied'));}")
    def cut():
        if entry=='ribbon':
            page.locator('.dm-workspace-ribbon').get_by_role('button',name='Couper',exact=True).click()
        elif entry=='context':
            page.locator('.dm-workspace-slide [data-dm-element-id=image]').click(button='right')
            menu(page,'Couper')
        else:page.keyboard.press('Control+x')
    operation(page,cut,'coupés')
    assert project(page)['slides'][0]['elements']==original
    def paste():
        if entry=='context':
            page.locator('.dm-workspace-slide').click(button='right',position={'x':5,'y':5})
            menu(page,'Coller')
        else:page.locator('.dm-workspace-ribbon').get_by_role('button',name='Coller',exact=True).click()
    operation(page,paste,'déplacés')
    expected=[e for e in original if e not in selected]+selected
    assert project(page)['slides'][0]['elements']==expected
    integrity(page)
    page.keyboard.press('Control+z');assert project(page)['slides'][0]['elements']==original
    page.keyboard.press('Control+y');assert project(page)['slides'][0]['elements']==expected
    assert not excel


def test_sources_modifiees_et_verrouillage(app):
    page,pid,excel=setup(app)
    select(page,['chart','text'])
    operation(page,lambda:page.keyboard.press('Control+x'),'coupés')
    page.keyboard.press('ArrowRight')
    changed=project(page)
    slide(page,1)
    operation(page,lambda:page.keyboard.press('Control+v'),'ont changé')
    assert project(page)==changed
    page.keyboard.press('Control+z')  # restore the original positions, leaving the cut available
    slide(page,1)
    operation(page,lambda:page.keyboard.press('Control+v'),'déplacés')
    page.keyboard.press('Control+z')
    slide(page,0)
    select(page,['a','image'])
    organiser(page,'Verrouiller la position et la taille')
    locked=project(page)
    operation(page,lambda:page.keyboard.press('Control+x'),'verrouillé')
    assert project(page)==locked
    assert not excel


def test_non_regression_objet_individuel(app):
    page,pid,excel=setup(app)
    before=project(page)['slides'][0]['elements']
    original=next(e for e in before if e['elementId']=='text')
    select(page,['text'])
    operation(page,lambda:page.keyboard.press('Control+c'),'copié')
    operation(page,lambda:page.keyboard.press('Control+v'),'collé')
    copied=next(e for e in project(page)['slides'][0]['elements'] if e['elementId'] not in IDS)
    check_copy([original],[copied])
    select(page,['text'])
    operation(page,lambda:page.keyboard.press('Control+x'),'coupé')
    assert not any(e['elementId']=='text' for e in project(page)['slides'][0]['elements'])
    slide(page,1)
    operation(page,lambda:page.keyboard.press('Control+v'),'collé')
    check_copy([original],project(page)['slides'][1]['elements'])
    integrity(page)
    assert not excel
