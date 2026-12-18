"""Clipboard journeys on real TRAME, temporary projects, real keyboard paste.

ClipboardItem fixtures emulate Excel formats; they do not claim to test Excel.
"""
import pytest
from test_phase5_sidebar_donnees import trame  # noqa: F401

EXCEL_TSV = "Fonds\tVL\tPerformance\r\nPEQ\t105,25\t4,35 %\r\nPGF\t98,70\t-1,20 %\r\nOI29\t101,00\t0,00 %\r\n"


@pytest.fixture
def app(navigateur, trame):
    contexts=[]
    errors=[]
    def start(specs=None):
        context=navigateur.new_context(viewport={"width":1600,"height":1000},permissions=["clipboard-read","clipboard-write"])
        contexts.append(context)
        context.add_init_script("localStorage.setItem('trame-nom',JSON.stringify('Test'))")
        context.add_init_script("window.TRAME_PARIS_TODAY='2026-08-31'")   # P10-26 (D3) : ancre PIT Paris déterministe = fin des données synthétiques
        page=context.new_page()
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto(trame+'/donnees')
        page.wait_for_function('window.DeckMaker && DeckMaker.utils')
        pid=page.evaluate("""async()=>{
          const r=await fetch('api/projets',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({nom:'Clipboard batch 3 synthetique',auteur:'Test'})});
          const p=await r.json();return p.projectId;
        }""")
        if specs:
            page.evaluate("""async([id,specs])=>{
              const p=await(await fetch('api/projets/'+id)).json();
              p.reportingDate='2026-08-31';
              p.slides[0].elements=specs.map((spec,i)=>{
                const e=DeckMaker.utils.createElement('table');e.elementId='t'+i;
                const proto=structuredClone(e.style.columnStyles.c1);
                e.layout=spec.layout||{x:i?.55:.03,y:.1,width:.35,height:.3,rotation:0};
                e.content.columns=Array.from({length:spec.cols},(_,c)=>({columnKey:'c'+(c+1),header:'Col '+(c+1)}));
                e.content.rows=Array.from({length:spec.rows},(_,r)=>({rowKey:'r'+(r+1),cells:Object.fromEntries(e.content.columns.map((c,ci)=>[c.columnKey,{value:spec.values?spec.values[r][ci]:`T${i} ${r}/${ci}`,bindingId:null}]))}));
                e.style.columnStyles=Object.fromEntries(e.content.columns.map(c=>[c.columnKey,structuredClone(proto)]));
                e.bindings=[];
                if(spec.style)Object.assign(e.style,spec.style);
                if(spec.merges)e.content.merges=spec.merges;
                if(spec.link){e.bindings=[{bindingId:'financial-'+i,role:'cell',label:'Synthetic NAV',seriesId:'fixture_fonds|ZZF01 XX|NAV',universeId:'fixture_fonds',dateRule:{kind:'report'},observation:{requested:'2026-08-31',observed:'2026-08-31'}}];e.content.rows[0].cells.c2={value:108.31,bindingId:'financial-'+i};}
                if(spec.locked)e.locked=true;
                return e;
              });
              specs.forEach((spec,i)=>{if(spec.slide===1){
                const e=p.slides[0].elements.find(e=>e.elementId==='t'+i);
                if(!p.slides[1])p.slides.push(DeckMaker.utils.createBlankSlide());
                p.slides[1].elements.push(e);p.slides[0].elements=p.slides[0].elements.filter(x=>x!==e);
              }});
              const r=await fetch('api/projets/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,auteur:'Test',base:p.trame.revision})});
              if(!r.ok)throw Error(await r.text());
            }""",[pid,specs])
        page.goto(trame+'/projets/'+pid)
        page.wait_for_selector('.dm-workspace-slide')
        page.evaluate("""()=>{window.__pasteEvents=[];document.addEventListener('paste',e=>__pasteEvents.push({trusted:e.isTrusted,types:[...e.clipboardData.types]}),true)}""")
        page.evaluate("""()=>{window.__copyEvents=[];window.addEventListener('copy',e=>__copyEvents.push({trusted:e.isTrusted,html:e.clipboardData.getData('text/html')}))}""")
        return page,pid
    yield start
    for context in contexts:context.close()
    assert not errors,errors


def paste(page,text,html=None):
    page.evaluate("""async([text,html])=>{
      const data={'text/plain':new Blob([text],{type:'text/plain'})};
      if(html!==null)data['text/html']=new Blob([html],{type:'text/html'});
      await navigator.clipboard.write([new ClipboardItem(data)]);
    }""",[text,html])
    paste_current(page)


def paste_current(page):
    previous=page.evaluate('()=>__pasteEvents.length')
    page.keyboard.press('Control+v')
    page.wait_for_function('n=>__pasteEvents.length>n',arg=previous)
    assert page.evaluate('()=>__pasteEvents.at(-1).trusted')


def save(page,pid):
    page.keyboard.press('Escape')
    page.locator('.dm-workspace-canvas').click(position={"x":5,"y":5})
    with page.expect_response(lambda r:r.request.method=='PUT' and '/api/projets/' in r.url) as response:
        page.keyboard.press('Control+s')
    assert response.value.ok,response.value.text()
    return page.evaluate("id=>fetch('api/projets/'+id).then(r=>r.json())",pid)


def tables(p):
    return [e for s in p['slides'] for e in s['elements'] if e['kind']=='table']


def values(t):
    return [[r['cells'][c['columnKey']]['value'] for c in t['content']['columns']] for r in t['content']['rows']]


def test_p512_a_native_edit_history_save_reload(app):
    page,pid=app()
    page.locator('.dm-workspace-canvas').click(position={"x":5,"y":5})
    paste(page,EXCEL_TSV)
    assert page.locator('.dm-workspace-slide .dm-workspace-el--table').count()==1
    created=tables(save(page,pid))[0]
    assert len(created['content']['rows'])==4 and len(created['content']['columns'])==3
    assert created['style']['showHeader'] is False
    assert values(created)==[['Fonds','VL','Performance'],['FUND_A',105.25,4.35],['FUND_D',98.7,-1.2],['FUND_E',101,0]]
    node=page.locator(f".dm-workspace-slide [data-dm-element-id='{created['elementId']}']")
    assert node.locator('th').count()==0
    assert node.locator('td[data-dm-row=r2][data-dm-col=c3]').inner_text()=='4,35\u202f%'
    node.locator("td[data-dm-row=r2][data-dm-col=c1]").dblclick()
    page.keyboard.press('Control+a')
    page.keyboard.insert_text('FUND_A modifie')
    page.keyboard.press('Escape')
    edited=tables(save(page,pid))[0]
    assert values(edited)[1][0]=='FUND_A modifie'
    page.locator('[data-ref=btnUndo]').click()
    assert tables(save(page,pid))[0]==created
    page.locator('[data-ref=btnUndo]').click()
    assert tables(save(page,pid))==[]
    for _ in range(2):page.locator('[data-ref=btnRedo]').click()
    assert tables(save(page,pid))[0]==edited
    page.reload()
    page.wait_for_selector('.dm-workspace-slide .dm-workspace-el--table')
    assert tables(save(page,pid))[0]==edited


def test_p512_b_empty_cells_types_and_ambiguous_text(app):
    page,pid=app()
    page.locator('.dm-workspace-canvas').click(position={"x":5,"y":5})
    paste(page,'\t0\t-2,5\t31/08/2026\t4,35 %\t00123\t1,234\t€ 1 234,50\t\r\n\t\t\t\t\t\t\t\t\r\n')
    t=tables(save(page,pid))[0]
    assert values(t)==[['',0,-2.5,'2026-08-31',4.35,'00123','1,234',1234.5,''],['']*9]
    assert t['style']['cellStyles']['r1']['c4']['format']['kind']=='date'
    assert t['style']['cellStyles']['r1']['c5']['format']['kind']=='percent'
    assert t['style']['cellStyles']['r1']['c8']['format']=={'kind':'currency','decimals':2,'currency':'EUR'}
    assert len(t['content']['columns'])==9 and len(t['content']['rows'])==2


HTML_EXCEL='''<html xmlns:x="urn:schemas-microsoft-com:office:excel"><head><style>
.xl65 {font-weight:700;font-style:italic;background:#FFFF00;color:#FF0000;text-align:right;mso-number-format:"0.00";}
</style></head><body><table><tr><td rowspan="2">Code</td><td class="xl65" x:num="1.234567">1,23</td><td>XX0000000200</td></tr>
<tr><td x:num="2" x:fmla="=1+1">2</td><td x:str>00123</td></tr></table></body></html>'''


def test_p512_g_html_priority_styles_merges_and_security(app):
    page,pid=app()
    page.locator('.dm-workspace-canvas').click(position={"x":5,"y":5})
    paste(page,'FAUX\tFAUX',HTML_EXCEL)
    t=tables(save(page,pid))[0]
    assert values(t)==[['Code',1.234567,'XX0000000200'],['',2,'00123']]
    assert t['content']['merges']==[{'rowKey':'r1','columnKey':'c1','rowSpan':2,'colSpan':1}]
    assert t['style']['cellStyles']['r1']['c2']=={'format':{'kind':'number','decimals':2,'currency':None},'bold':True,'italic':True,'color':'#FF0000','background':'#FFFF00','align':'right'}
    assert page.locator('.dm-workspace-slide .dm-workspace-el').count()==1
    # Also test raw hostile HTML before browser clipboard sanitization.
    requests=[]
    page.on('request',lambda r:requests.append(r.url) if 'clipboard-invalid.example' in r.url else None)
    hostile='<style>.a{background:url(https://clipboard-invalid.example/css);color:#123456}</style><table><tr><td class="a" onclick="window.__attacked=1">safe<script>window.__attacked=1</script><img src="https://clipboard-invalid.example/img" onerror="window.__attacked=1"></td></tr></table><iframe src="https://clipboard-invalid.example/frame"></iframe>'
    result=page.evaluate('html=>DeckMaker.workspace.tableClipboard.parse({html})',hostile)
    assert result['table']['rows']==[[{'value':'safe','style':{'color':'#123456'}}]]
    assert page.evaluate('()=>window.__attacked===undefined')
    assert requests==[]


def test_p512_refus_structure_and_slide_are_atomic(app):
    page,pid=app()
    before=save(page,pid)
    for count in (51,40):
        paste(page,('x\ty\r\n')*count)
        assert page.locator('.dm-workspace-toast__msg').filter(has_text='Collage refusé').count()>0
        assert page.locator('[data-ref=btnUndo]').is_disabled()
        assert save(page,pid)['slides']==before['slides']


def test_p512_technical_quoted_tsv_size_and_invalid_merges(app):
    page,_=app()
    parse=lambda data:page.evaluate('data=>DeckMaker.workspace.tableClipboard.parse(data)',data)
    quoted=parse({'text':'"a\tb"\t"line1\nline2"\r\n\t\r\n'})
    assert [[c['value'] for c in r] for r in quoted['table']['rows']]==[['a\tb','line1\nline2'],['','']]
    percent=parse({'html':'<table><tr><td x:num="0.043567" style=\'mso-number-format:"0.00%"\'>4,35%</td></tr></table>'})
    assert abs(percent['table']['rows'][0][0]['value']-4.3567)<1e-12
    for data in ({'text':'x\t'+('a'*1048576)}, {'text':'"unclosed\tx'}, {'html':'<table><tr><td rowspan="3">x</td></tr></table>'}):
        result=parse(data)
        assert not result['ok'] and 'refusé' in result['message']


def cell(page,eid,row,col):
    return page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}'] td[data-dm-row='{row}'][data-dm-col='{col}']")


def copy_range(page,eid,r0,c0,r1,c1):
    cell(page,eid,r0,c0).click()
    if (r0,c0)!=(r1,c1):cell(page,eid,r1,c1).click(modifiers=['Shift'])
    page.keyboard.press('Control+c')
    assert page.evaluate('()=>__copyEvents.at(-1).trusted && __copyEvents.at(-1).html.includes("data-deckmaker-element")')


def test_p513_c_range_to_other_table_source_formats_history_f5(app):
    source_values=[['A',1.2345,0],['',-2.5,'FR001']]
    style={'cellStyles':{'r1':{'c2':{'format':{'kind':'number','decimals':3,'currency':None},'bold':True,'background':'#FFFF00'}}}}
    page,pid=app([{'rows':2,'cols':3,'values':source_values,'style':style},{'rows':4,'cols':4}])
    before=tables(save(page,pid))
    copy_range(page,'t0','r1','c1','r2','c3')
    cell(page,'t1','r2','c2').click()
    paste_current(page)
    assert page.locator('.dm-workspace-slide .dm-workspace-el--table').count()==2
    after=tables(save(page,pid))
    assert after[0]==before[0]
    expected=values(before[1])
    for r in range(2):expected[r+1][1:4]=source_values[r]
    assert values(after[1])==expected
    for ri,row in enumerate(before[1]['content']['rows']):
        for ci,col in enumerate(before[1]['content']['columns']):
            if not (1<=ri<=2 and 1<=ci<=3):
                assert after[1]['content']['rows'][ri]['cells'][col['columnKey']]==row['cells'][col['columnKey']]
    own=after[1]['style']['cellStyles']['r2']['c3']
    assert own['format']=={'kind':'number','decimals':3,'currency':None} and own['bold'] and own['background']=='#FFFF00'
    page.locator('[data-ref=btnUndo]').click()
    assert tables(save(page,pid))==before
    page.locator('[data-ref=btnRedo]').click()
    assert tables(save(page,pid))==after


    # Persistence of the cross-table paste.
    page.reload()
    page.wait_for_selector('[data-dm-element-id=t1]')
    assert tables(save(page,pid))==after


def dimensions(page,eid):
    return page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}']").evaluate("""n=>{
      const scale=n.closest('.dm-workspace-slide').getBoundingClientRect().width/960;
      return {rows:[...n.querySelectorAll('tbody tr')].map(r=>parseFloat(getComputedStyle(r).height)/scale),cols:[...n.querySelectorAll('col')].map(c=>parseFloat(getComputedStyle(c).width)/scale)};
    }""")


def test_p513_d_growth_5x4_from_3x3_one_undo_and_sidebar(app):
    layout={'x':.55,'y':.15,'width':.27,'height':.24,'rotation':0}
    source_values=[[r*10+c for c in range(4)] for r in range(5)]
    page,pid=app([{'rows':5,'cols':4,'values':source_values},{'rows':3,'cols':3,'layout':layout}])
    before=tables(save(page,pid))
    old_size=dimensions(page,'t1')
    copy_range(page,'t0','r1','c1','r5','c4')
    cell(page,'t1','r1','c1').click()
    paste_current(page)
    shown=dimensions(page,'t1')
    assert len(shown['rows'])==5 and len(shown['cols'])==4
    assert all(abs(a-b)<1 for axis in ('rows','cols') for a,b in zip(old_size[axis],shown[axis]))
    after=tables(save(page,pid))
    assert values(after[1])==source_values and after[0]==before[0]
    assert after[1]['layout']['width']>layout['width'] and after[1]['layout']['height']>layout['height']
    page.locator('[data-ref=btnUndo]').click()
    assert tables(save(page,pid))==before
    page.locator('[data-ref=btnRedo]').click()
    assert tables(save(page,pid))==after
    page.reload()
    page.wait_for_selector('[data-dm-element-id=t1]')
    assert tables(save(page,pid))==after
    from test_phase5_sidebar_donnees import ouvrir_sidebar_clic_droit,sidebar
    ouvrir_sidebar_clic_droit(page,'t1')
    assert sidebar(page).locator('.dm-tdp-axis[data-axis=row]').count()==5
    assert sidebar(page).locator('.dm-tdp-axis[data-axis=col]').count()==4


def test_p513_e_slide_limits_ambiguous_selection_and_lock_atomic(app):
    layout={'x':.7,'y':.65,'width':.27,'height':.3,'rotation':0}
    page,pid=app([{'rows':5,'cols':4},{'rows':3,'cols':3,'layout':layout},{'rows':2,'cols':2,'locked':True,'layout':{'x':.4,'y':.05,'width':.2,'height':.2,'rotation':0}}])
    before=tables(save(page,pid))
    for target,disjoint in [('t1',False),('t1',True),('t2',False)]:
        copy_range(page,'t0','r1','c1','r5','c4')
        cell(page,target,'r1','c1').click()
        if disjoint:cell(page,target,'r2','c2').click(modifiers=['Control'])
        paste_current(page)
        assert page.locator('.dm-workspace-toast__msg').filter(has_text='Collage refusé').count()>0
        assert page.locator('[data-ref=btnUndo]').is_disabled()
        assert tables(save(page,pid))==before


def test_p513_f_bindings_new_ids_same_rules_no_unsolicited_queries(app):
    page,pid=app([{'rows':2,'cols':3,'link':True},{'rows':3,'cols':3}])
    # P6-21 : en Repérage ON, le vérificateur de statuts relit (lecture seule) la source d'une cellule reliée collée.
    # Ce test porte sur le collage : Repérage OFF pour que l'assertion « aucune requête » ne vise que le collage.
    if page.locator('[data-ref=btnDetect]').get_attribute('aria-checked')=='true':page.locator('[data-ref=btnDetect]').click()
    before=tables(save(page,pid))
    requests=[]
    page.on('request',lambda r:requests.append(r.url) if '/donnees/points?' in r.url else None)
    copy_range(page,'t0','r1','c1','r2','c3')
    cell(page,'t1','r1','c1').click()
    paste_current(page)
    after=tables(save(page,pid))
    assert after[0]==before[0]
    original=before[0]['bindings'][0]
    copied=next(b for b in after[1]['bindings'] if b.get('seriesId'))
    assert copied['bindingId']!=original['bindingId']
    assert {k:v for k,v in copied.items() if k!='bindingId'}=={k:v for k,v in original.items() if k!='bindingId'}
    assert values(after[1])[:2]==values(before[0])
    assert requests==[]
    # Existing financial destination remains protected, even with a valid packet.
    copy_range(page,'t1','r2','c1','r2','c1')
    cell(page,'t0','r1','c2').click()
    paste_current(page)
    assert 'liée aux données' in page.locator('.dm-workspace-toast__msg').last.inner_text()
    assert tables(save(page,pid))==after
    page.reload()
    page.wait_for_selector('[data-dm-element-id=t1]')
    assert tables(save(page,pid))==after


def test_p513_merges_complete_partial_and_destination_collision(app):
    merge={'rowKey':'r1','columnKey':'c1','rowSpan':1,'colSpan':2}
    source_values=[['Merged','','C'],['D','E','F']]
    page,pid=app([{'rows':2,'cols':3,'values':source_values,'merges':[merge]},{'rows':3,'cols':3}])
    before=tables(save(page,pid))
    copy_range(page,'t0','r1','c1','r2','c3')
    cell(page,'t1','r1','c1').click()
    paste_current(page)
    after=tables(save(page,pid))
    assert after[1]['content']['merges']==[merge] and after[0]==before[0]
    assert values(after[1])[:2]==source_values
    # A plain 1x2 range cannot silently split the existing 1x2 merge.
    copy_range(page,'t0','r2','c1','r2','c2')
    cell(page,'t1','r1','c1').click()
    paste_current(page)
    assert tables(save(page,pid))==after
    result=page.evaluate("e=>DeckMaker.workspace.ops07.extractTableRange(e,{r0:0,r1:0,c0:1,c1:2})",before[0])
    assert not result['ok'] and 'fusionnée' in result['message']


def test_p513_cells_lines_columns_same_table_and_between_slides(app):
    page,pid=app([{'rows':5,'cols':4},{'rows':5,'cols':4,'slide':1}])
    expected=values(tables(save(page,pid))[0])
    cases=[('r1','c1','r1','c1','r4','c4',0,0,1,1,3,3),('r1','c1','r1','c3','r5','c1',0,0,1,3,4,0),('r1','c1','r2','c1','r3','c1',0,0,2,1,2,0)]
    for r0,c0,r1,c1,dr,dc,sr,sc,nr,nc,tr,tc in cases:
        copied=[row[sc:sc+nc] for row in expected[sr:sr+nr]]
        copy_range(page,'t0',r0,c0,r1,c1)
        cell(page,'t0',dr,dc).click()
        paste_current(page)
        for r in range(nr):expected[tr+r][tc:tc+nc]=copied[r]
        assert values(tables(save(page,pid))[0])==expected
    before=save(page,pid)
    copy_range(page,'t0','r1','c1','r2','c2')
    page.locator('.dm-workspace-thumbs [data-dm-slide-id]').nth(1).click()
    cell(page,'t1','r2','c2').click()
    paste_current(page)
    after=save(page,pid)
    assert after['slides'][0]==before['slides'][0]
    result=values(tables(after)[1])
    assert [r[1:3] for r in result[1:3]]==[r[:2] for r in expected[:2]]
    page.reload()
    page.wait_for_selector('.dm-workspace-slide')
    page.locator('.dm-workspace-thumbs [data-dm-slide-id]').nth(1).click()
    page.wait_for_selector('[data-dm-element-id=t1]')
    assert save(page,pid)['slides']==after['slides']


def test_p513_growth_preserves_existing_matching_merge(app):
    merge={'rowKey':'r1','columnKey':'c1','rowSpan':1,'colSpan':2}
    content=[['Merged','','C'],['D','E','F']]
    layout={'x':.55,'y':.1,'width':.25,'height':.2,'rotation':0}
    page,pid=app([{'rows':2,'cols':3,'values':content,'merges':[merge]},
                  {'rows':1,'cols':2,'values':[['','']],'merges':[merge],'layout':layout}])
    before=tables(save(page,pid))
    copy_range(page,'t0','r1','c1','r2','c3')
    cell(page,'t1','r1','c1').click()
    paste_current(page)
    after=tables(save(page,pid))
    assert after[0]==before[0] and values(after[1])==content
    assert after[1]['content']['merges']==[merge]
    assert after[1]['layout']['width']>layout['width'] and after[1]['layout']['height']>layout['height']
    copy_range(page,'t0','r2','c1','r2','c2')
    cell(page,'t1','r1','c1').click()
    paste_current(page)
    assert tables(save(page,pid))==after


def test_batch3_cohabitation_excel_native_to_table_growth_sidebar_history_f5(app):
    from test_phase5_sidebar_donnees import ouvrir_sidebar_clic_droit,sidebar,cellule,relier_et_choisir,attendre_resultats,valider,valeurs_slide
    layout={'x':.65,'y':.05,'width':.25,'height':.2,'rotation':0}
    page,pid=app([{'rows':3,'cols':3,'layout':layout}])
    text='Fonds\tVL\tPerformance\tDate\r\nPEQ\t105,25\t4,35 %\t31/08/2026\r\nPGF\t98,70\t-1,20 %\t31/07/2026\r\nOI29\t101,00\t0,00 %\t30/06/2026\r\nTOTAL\t0\t\t\r\n'
    page.locator('.dm-workspace-canvas').click(position={'x':5,'y':5})
    paste(page,text)
    imported=next(t for t in tables(save(page,pid)) if t['elementId']!='t0')
    eid=imported['elementId']
    cell(page,eid,'r2','c1').dblclick()
    page.keyboard.press('Control+a');page.keyboard.insert_text('FUND_A cohab');page.keyboard.press('Escape')
    source=next(t for t in tables(save(page,pid)) if t['elementId']==eid)
    copy_range(page,eid,'r1','c1','r5','c4')
    cell(page,'t0','r1','c1').click()
    paste_current(page)
    before=save(page,pid)
    target=next(t for t in tables(before) if t['elementId']=='t0')
    assert values(target)==values(source)
    assert len(target['content']['rows'])==5 and len(target['content']['columns'])==4
    ouvrir_sidebar_clic_droit(page,'t0')
    assert sidebar(page).locator('.dm-tdp-axis[data-axis=row]').count()==5
    assert sidebar(page).locator('.dm-tdp-axis[data-axis=col]').count()==4
    cellule(page,'L2C2').click()
    relier_et_choisir(page,'ZZF02 XX','1m')
    attendre_resultats(page)
    display=valeurs_slide(page,'t0')
    sidebar(page).locator('[data-act=preview]').click()
    page.wait_for_selector('.dm-workspace-cell--apercu')
    sidebar(page).locator('[data-act=preview]').click()
    page.wait_for_function('()=>!document.querySelector(".dm-workspace-cell--apercu")')
    assert valeurs_slide(page,'t0')==display
    valider(page)
    linked=save(page,pid)
    current=next(t for t in tables(linked) if t['elementId']=='t0')
    bid=current['content']['rows'][1]['cells']['c2']['bindingId']
    binding=next(b for b in current['bindings'] if b['bindingId']==bid)
    assert binding['dateRule']=={'kind':'offset','n':1,'unit':'months'}
    assert binding['observation']=={'requested':'2026-07-31','observed':'2026-07-31'}
    assert current['content']['rows'][1]['cells']['c2']['value']==207.31
    assert next(t for t in tables(linked) if t['elementId']==eid)==source
    copy_range(page,eid,'r1','c1','r5','c4')
    cell(page,'t0','r5','c4').click()
    paste_current(page)
    assert save(page,pid)['slides']==linked['slides']
    page.locator('[data-ref=btnUndo]').click()
    assert save(page,pid)['slides']==before['slides']
    page.locator('[data-ref=btnRedo]').click()
    assert save(page,pid)['slides']==linked['slides']
    page.reload()
    page.wait_for_selector('.dm-workspace-slide .dm-workspace-el--table')
    assert save(page,pid)['slides']==linked['slides']
