"""Géométrie et historique des zones de texte dans le vrai Workspace."""
import json
import io
import os
from pathlib import Path

import pytest
from playwright.sync_api import expect

from test_p5_batch3_clipboard import app, save  # noqa: F401
from test_phase5_sidebar_donnees import trame  # noqa: F401

PROOF = Path(os.environ.get('TRAME_P12_04_DIR', 'docs/verification/p12_04'))
TAG = os.environ.get('TRAME_P12_04_RUN', 'local')


@pytest.fixture(scope='module', autouse=True)
def exports_synthetiques_actifs():
    # Les serveurs de ce module utilisent exclusivement les répertoires temporaires du banc.
    with pytest.MonkeyPatch.context() as contexte:
        contexte.setenv('TRAME_EXPORT_PPTX', '1')
        contexte.setenv('TRAME_EXPORT_PDF', '1')
        yield


def current(page):
    return page.evaluate('TrameAtelier.courant().getProject()')


def seed(app, specs):
    page, pid = app()
    page.evaluate("""async ([id,specs]) => {
      const p=await (await fetch('api/projets/'+id)).json(), U=DeckMaker.utils;
      p.slides=specs.map(({text,style,layout,paragraphs},i)=>{
        const slide=i===0?p.slides[0]:U.createBlankSlide(),e=U.createElement('text');
        e.elementId='text-'+i;
        Object.assign(e.layout,layout);
        Object.assign(e.style,style);
        e.content={text,paragraphs:paragraphs||U.text.fromPlainText(text)};
        slide.elements=[e];
        return slide;
      });
      const r=await fetch('api/projets/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({projet:p,auteur:'Test',base:p.trame.revision})});
      if(!r.ok)throw Error(await r.text());
    }""", [pid,specs])
    page.reload()
    page.wait_for_selector('.dm-workspace-slide')
    page.evaluate('document.fonts.ready')
    return page, pid


def measure(node):
    return node.evaluate("""node=>{
      const slide=node.closest('.dm-workspace-slide').getBoundingClientRect();
      const rect=r=>[r.x-slide.x,r.y-slide.y,r.width,r.height];
      const inner=node.querySelector('.dm-workspace-text__inner'), css=getComputedStyle(inner), glyph=[];
      const walker=document.createTreeWalker(inner,NodeFilter.SHOW_TEXT),range=document.createRange();
      const round=a=>a.map(x=>Math.round(x*1000)/1000);
      for(let t=walker.nextNode();t;t=walker.nextNode()) for(let i=0;i<t.length;i++) {
        if(t.data[i]==='\\n') continue;
        range.setStart(t,i);range.setEnd(t,i+1);
        glyph.push(round(rect(range.getBoundingClientRect())));
      }
      return {box:round(rect(node.getBoundingClientRect())), inner:round(rect(inner.getBoundingClientRect())),
        glyph,font:css.fontSize,line:css.lineHeight,alignment:css.textAlign};
    }""")


def selected(page,index):
    node=page.locator(f'.dm-workspace-slide [data-dm-element-id="text-{index}"]')
    node.click(position={'x':4,'y':4})
    return node


def test_a_calibri_500_double_clic(app):
    page,pid=seed(app,[{'text':'A','style':{'fontFamily':'Calibri','fontSizePt':500},
        'layout':{'x':.31,'y':.01,'width':.30,'height':.68,'rotation':0}}])
    node=selected(page,0)
    original=current(page)
    before=measure(node)
    PROOF.mkdir(parents=True,exist_ok=True)
    page.screenshot(path=str(PROOF/f'{TAG}-a-selection.png'))
    node.dblclick(position={'x':130,'y':300})
    expect(node.locator('[contenteditable=true]')).to_be_visible()
    initial_edit=measure(node)
    # Un déplacement de la sélection après l'ouverture emprunte le même
    # chemin que la sélection d'un mot par le double-clic natif.
    page.keyboard.press('End')
    with page.expect_event('console', predicate=lambda m:m.text=='p12-selection'):
        page.evaluate("""() => document.addEventListener('selectionchange',
          ()=>console.log('p12-selection'), {once:true})""")
        page.keyboard.press('Shift+ArrowLeft')
    during=measure(node)
    unchanged_during=current(page)==original
    page.screenshot(path=str(PROOF/f'{TAG}-a-edition.png'))
    page.keyboard.press('Escape')
    expect(node.locator('[contenteditable=true]')).to_have_count(0)
    after=measure(node)
    page.keyboard.press('Control+z')
    page.keyboard.press('Control+y')
    unchanged_after=current(page)==original
    (PROOF/f'{TAG}-a-mesures.json').write_text(json.dumps({'selection':before,'entree':initial_edit,'edition':during,
        'sortie':after,'model_during':unchanged_during,'model_after_history':unchanged_after},indent=2),encoding='utf-8')
    assert unchanged_during and unchanged_after
    assert before==initial_edit==during==after


def spec(text, size, family, align='left', anchor='top', *, margins=None, line=None, layout=None, runs=None):
    style={'fontFamily':family,'fontSizePt':size,'align':align,'verticalAlign':anchor}
    if margins is not None:
        style['textMarginsPt']=dict(zip(('top','right','bottom','left'),margins))
    result={'text':text,'style':style,
            'layout':layout or {'x':.13,'y':.13,'width':.62,'height':.62,'rotation':0}}
    if line or runs:
        result['paragraphs']=[{'runs':runs or [{'text':text,'style':{}}],'level':0,'list':None}]
        if line:
            result['paragraphs'][0]['lineSpacing']={'mode':'exact','value':line}
    return result


def test_stabilite_matrice(app):
    specs=[
        spec('A',500,'Calibri','center','bottom',line=300,layout={'x':.15,'y':.21,'width':.59,'height':.65,'rotation':0}),
        spec('m',1,'Arial','right','middle',margins=(0,0,0,0),
             layout={'x':.32,'y':.2,'width':.025,'height':.03,'rotation':0}),
        spec('Un\ndeux\n\ntrois',12,'Segoe UI','center','bottom',margins=(3,8,2,5)),
        spec('un texte un peu long\nsur deux lignes',100,'Calibri','center','middle'),
        spec('6',700,'Arial','left','top',margins=(3.6,7.2,3.6,7.2),
             layout={'x':.10,'y':-.16,'width':.49,'height':1.4,'rotation':0}),
        spec('A',4000,'Arial','right','middle',
             layout={'x':.31,'y':.3,'width':.14,'height':.16,'rotation':18}),
        spec('Date \ufffc',12,'Arial','left','middle',runs=[{'text':'Date ','style':{}},
             {'text':'\ufffc','style':{},'field':{'fieldId':'fixture-date','value':'2026-08-31',
              'bindingId':None,'format':{'kind':'date','decimals':0,'currency':None,'pattern':'d mmmm yyyy'},
              'dateRule':{'kind':'report'}}}]),
    ]
    page,pid=seed(app,specs)
    original=current(page)
    diagnostics=[]
    for zoom in ('0.75','1.25'):
        page.get_by_label('Niveau de zoom de la slide').select_option(zoom)
        for i,s in enumerate(specs):
            page.locator('.dm-workspace-thumb').nth(i).click()
            node=page.locator(f'.dm-workspace-slide [data-dm-element-id="text-{i}"]')
            node.click()
            before=measure(node)
            for key in ('F2','F2'):
                page.keyboard.press(key)
                expect(node.locator('[contenteditable=true]')).to_be_attached()
                during=measure(node)
                assert current(page)==original
                page.keyboard.press('Escape')
                expect(node.locator('[contenteditable=true]')).to_have_count(0)
                after=measure(node)
                diagnostics.append({'size':s['style']['fontSizePt'],'zoom':zoom,
                                    'selection':before,'edition':during,'sortie':after})
    (PROOF/f'{TAG}-matrice.json').write_text(json.dumps(diagnostics,indent=2),encoding='utf-8')
    assert current(page)==original
    differences=[(d['size'],d['zoom'],d['selection']['inner'],d['edition']['inner']) for d in diagnostics
                 if d['selection']!=d['edition'] or d['selection']!=d['sortie']]
    assert differences==[]


def test_saisie_reelle_historique_f5_et_exports(app):
    page,pid=seed(app,[
        spec('A',12,'Calibri',layout={'x':.13,'y':.13,'width':.62,'height':.04,'rotation':0}),
        spec('6',700,'Arial',margins=(3.6,7.2,3.6,7.2),
             layout={'x':.10,'y':-.16,'width':.49,'height':1.4,'rotation':0}),
    ])
    before=current(page)
    node=selected(page,0)
    dim=measure(node)['box']
    page.keyboard.press('F2')
    expect(node.locator('[contenteditable=true]')).to_be_attached()
    page.keyboard.insert_text('Ligne 1')
    for n in range(2,7):
        page.keyboard.press('Enter')
        page.keyboard.insert_text(f'Ligne {n}')
    assert measure(node)['box'][3]>dim[3]
    assert current(page)==before
    page.keyboard.press('Escape')
    after=current(page)
    assert after['slides'][0]['elements'][0]['layout']['height']>before['slides'][0]['elements'][0]['layout']['height']
    for key in ('x','y','width','rotation'):
        assert after['slides'][0]['elements'][0]['layout'][key]==before['slides'][0]['elements'][0]['layout'][key]
    assert after['slides'][0]['elements'][0]['content']['text']=='\n'.join(f'Ligne {n}' for n in range(1,7))
    # Une session sans changement ne doit pas intercaler de pas d'historique.
    page.keyboard.press('F2')
    expect(node.locator('[contenteditable=true]')).to_be_attached()
    page.keyboard.press('Escape')
    page.keyboard.press('Control+z')
    assert current(page)['slides']==before['slides']
    page.keyboard.press('Control+y')
    assert current(page)['slides']==after['slides']
    saved=save(page,pid)
    page.reload()
    expect(page.locator('.dm-workspace-slide')).to_be_visible()
    assert current(page)['slides']==saved['slides']==after['slides']
    page.locator('.dm-workspace-thumb').nth(1).screenshot(path=str(PROOF/f'{TAG}-miniature-700.png'))
    from pypdf import PdfReader
    from pptx import Presentation
    base=page.url.split('/projets/')[0]+f'/api/projets/{pid}/export'
    body={'revision':saved['trame']['revision'],'confirmations':[]}
    report=page.request.post(base+'/rapport',data=body,timeout=90000)
    assert report.ok,report.text()
    body['confirmations']=report.json().get('confirmationsRequises') or []
    documents={}
    for ext in ('pdf','pptx'):
        response=page.request.post(base+'.'+ext,data=body,timeout=90000)
        assert response.ok,response.text()
        documents[ext]=response.body()
        (PROOF/f'{TAG}-textes.{ext}').write_bytes(response.body())
    pdf=PdfReader(io.BytesIO(documents['pdf']))
    assert len(pdf.pages)==2 and 'Ligne 6' in pdf.pages[0].extract_text() and '6' in pdf.pages[1].extract_text()
    pptx=Presentation(io.BytesIO(documents['pptx']))
    shape,=pptx.slides[1].shapes
    assert shape.text=='6' and shape.top<0
    assert shape.text_frame.paragraphs[0].runs[0].font.size.pt==700
    assert shape.text_frame.paragraphs[0].runs[0].font.name=='Arial'
    assert shape.text_frame.margin_top.pt==pytest.approx(3.6)
    assert shape.text_frame.margin_left.pt==pytest.approx(7.2)
    (PROOF/f'{TAG}-saisie-exports.json').write_text(json.dumps({
        'layout_before':before['slides'][0]['elements'][0]['layout'],
        'layout_after':after['slides'][0]['elements'][0]['layout'],
        'pdf_pages':len(pdf.pages),'pptx_objects':len(pptx.slides[1].shapes),
        'pptx_font_pt':700,'pptx_top_emu':shape.top},indent=2),encoding='utf-8')
