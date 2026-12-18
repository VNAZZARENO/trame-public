"""Compatibilité des caches Phase 6, sans interprétation de formule ni lecture DataLoader."""
import copy
import io
import json
from pathlib import Path
import pytest
from pptx import Presentation
from trame import export_formats as F
from test_export_formats_parite import page  # noqa:F401
from conftest import fixture_projet

@pytest.mark.parametrize('value',[.0435,-.012,.0,-.0,1.0,.01005,-.01005,1e-7,1234.56789])
def test_fractional_percent_matches_workspace(page,value):
    f={'kind':'percent','decimals':2,'currency':None,'percentBasis':'fraction'}
    field={**f,'plusSign':True,'thousands':False,'suffix':'an'}
    # Le transport Playwright de 0.0 le code comme -0 ; JSON préserve ici le signe réellement fourni.
    js=page.evaluate('s=>{const a=JSON.parse(s);return [DeckMaker.utils.formatNumber(a.v,a.f),DeckMaker.utils.formatTextField({value:a.v,format:a.field})];}',json.dumps({'v':value,'f':f,'field':field}))
    assert F.format_nombre(value,f)==js[0]
    assert F.format_champ({'value':value,'format':field})==js[1]
    old=dict(f);old.pop('percentBasis')
    assert F.format_nombre(value,old)==page.evaluate('s=>{const a=JSON.parse(s);return DeckMaker.utils.formatNumber(a.v,a.f);}',json.dumps({'v':value,'f':old}))

@pytest.mark.parametrize('value,formula',[(None,{'error':'#SOURCE!'}),(None,{'error':'#CYCLE!'}),(True,{'error':None}),(False,{'error':None})])
def test_formula_cell_text_matches_workspace(page,value,formula):
    table={'elementId':'synthetic','kind':'table','content':{'columns':[{'columnKey':'c','header':''}],'rows':[{'rowKey':'r','cells':{'c':{'value':value,'bindingId':None,'formula':formula}}}]},
           'style':{'showHeader':False,'columnStyles':{}}}
    js=page.evaluate('e=>{const node=document.createElement("div");DeckMaker.workspace.tables.render(node,e);return node.querySelector("td").textContent;}',table)
    assert F.texte_cellule(value,{'kind':'text'},formula)[0]==js

def test_native_export_uses_saved_formula_values_errors_and_both_observations(client,enregistrer,reglages,monkeypatch):
    from trame import donnees
    # L'export doit rester une photographie des valeurs enregistrées, sans réseau ni calcul FX.
    def network_forbidden(*a,**kw):raise AssertionError('DataLoader call during export')
    for name in ['points','construire','catalogue']:
        if hasattr(donnees,name):monkeypatch.setattr(donnees,name,network_forbidden)
    p=fixture_projet();table=copy.deepcopy(next(e for s in p['slides'] for e in s['elements'] if e['kind']=='table'))
    table['elementId']='synthetic-cache';table['bindings']=[];table['style']['showHeader']=False
    table['content']={'columns':[{'columnKey':'c1','header':'Saved'},{'columnKey':'c2','header':'Legacy'},{'columnKey':'c3','header':'Error'}],
      'rows':[{'rowKey':'r1','cells':{'c1':{'value':.0435,'bindingId':None,'formula':{'expr':'=PERF_SOURCE("1M")','dialect':'trame-fr-1','state':'valid','error':None,'signature':'v1:00000000','sourceBindingId':'bnd-source'}},
        'c2':{'value':4.35,'bindingId':None},'c3':{'value':None,'bindingId':None,'formula':{'expr':'=1/0','dialect':'trame-fr-1','state':'error','error':'#DIV/0!','signature':'v1:00000000'}}}}]}
    fmt={'kind':'percent','decimals':2,'currency':None}
    table['style']['columnStyles']={k:{'format':dict(fmt,**({'percentBasis':'fraction'} if k=='c1' else {}))} for k in ('c1','c2','c3')}
    table['style'].pop('cellStyles',None);table['style'].pop('rowStyles',None)
    table['bindings']=[{'bindingId':'bnd-source','role':'series','seriesId':'fixture|SYNTHETIC|NAV','universeId':'fixture','label':'SYNTHETIC','dateRule':{'kind':'report'},
      'observation':{'requested':'2026-08-31','observed':'2026-08-31'},'performance':{'version':'level-return-1','period':'1M','maxAgeDays':7,
      'source':{'kind':'nav_level','currency':'UNKNOWN','distributions':'unknown','sameSeries':True},
      'start':{'requested':'2026-07-31','observed':'2026-07-31','value':100},'end':{'requested':'2026-08-31','observed':'2026-08-31','value':104.35}}}]
    p['slides']=[{**p['slides'][0],'elements':[table]}];p.pop('sections',None);p.pop('layouts',None)
    p.update(calculationContract='trame-calc-1',formulaSourceContract='trame-source-1',reportingDate='2026-08-31')
    reglages.phase6_calculations=True;reglages.phase6_formula_sources=True
    saved=enregistrer(p);path=reglages.projets/(saved['projectId']+'.json');before=path.read_bytes()
    r=client.post('/api/projets/'+saved['projectId']+'/export.pptx',json={'revision':saved['trame']['revision']})
    assert r.status_code==200,r.text
    prs=Presentation(io.BytesIO(r.content));shape=next(s for s in prs.slides[0].shapes if s.has_table)
    assert [shape.table.cell(0,c).text for c in range(3)]==['4,35\u00a0%','4,35\u202f%','#DIV/0!']
    assert str(shape.table.cell(0,2).text_frame.paragraphs[0].runs[0].font.color.rgb)=='B42318'
    assert '31/07/2026' in shape._element.xml and '31/08/2026' in shape._element.xml
    assert '1 liaison DataLoader — 2 observations (début et fin)' in shape._element.xml
    assert '2 valeur(s) DataLoader' not in shape._element.xml
    assert path.read_bytes()==before

def test_percent_excel_format_keeps_fraction_values_native():
    f={'kind':'percent','decimals':2,'percentBasis':'fraction'}
    assert F.format_excel(f)=='#,##0.00"\u00a0"%'
    assert F.format_excel({'kind':'percent','decimals':2})=='#,##0.00" %"'

def test_all_essential_functions_export_their_saved_cache_without_evaluation(client,enregistrer,reglages):
    p=fixture_projet();e=copy.deepcopy(next(e for s in p['slides'] for e in s['elements'] if e['kind']=='table'))
    values=[('PERF','=PERF(110;100)',.1),('SOMME','=SOMME(1;2;3)',6),('MOYENNE','=MOYENNE(2;4)',3),('MIN','=MIN(-2;4)',-2),
      ('MAX','=MAX(-2;4)',4),('NB','=NB(1;2)',2),('SI','=SI(VRAI;VRAI;FAUX)',True),('SIERREUR','=SIERREUR(1/0;7)',7),
      ('ARRONDI','=ARRONDI(2,675;2)',2.68),('ABS','=ABS(-25)',25),('SOMMEPROD','=SOMMEPROD(A1:A2;B1:B2)',11),
      ('PERF_SOURCE','=PERF_SOURCE("1M")',.0435)]
    e['bindings']=[];e['content']={'columns':[{'columnKey':'c1','header':'Fonction'},{'columnKey':'c2','header':'Cache'}],
       'rows':[{'rowKey':'r'+str(i),'cells':{'c1':{'value':name,'bindingId':None},'c2':{'value':value,'bindingId':None,'formula':{'expr':expr,'dialect':'trame-fr-1','state':'valid','error':None,'signature':'v1:00000000'}}}} for i,(name,expr,value) in enumerate(values)]}
    e['style'].update(showHeader=False,columnStyles={'c1':{'format':{'kind':'text','decimals':0,'currency':None}},'c2':{'format':{'kind':'number','decimals':2,'currency':None}}})
    e['style'].pop('cellStyles',None);e['style'].pop('rowStyles',None)
    p['slides']=[{**p['slides'][0],'elements':[e]}];p.pop('sections',None);p.pop('layouts',None);p['calculationContract']='trame-calc-1'
    reglages.phase6_calculations=True
    saved=enregistrer(p);r=client.post('/api/projets/'+saved['projectId']+'/export.pptx',json={'revision':saved['trame']['revision']})
    assert r.status_code==200,r.text
    t=next(sh.table for sh in Presentation(io.BytesIO(r.content)).slides[0].shapes if sh.has_table)
    expected=['0,10','6,00','3,00','-2,00','4,00','2,00','VRAI','7,00','2,68','25,00','11,00','0,04']
    assert [t.cell(i,1).text for i in range(12)]==expected
