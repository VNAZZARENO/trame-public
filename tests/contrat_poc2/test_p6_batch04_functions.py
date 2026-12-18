"""Oracles du cahier et Decimal ; parseur fermé utilisé par les formules enregistrées."""
from decimal import Decimal
import pytest

@pytest.fixture(scope='module')
def engine(contrat):
    for name in ['formula-preview','formula-functions','formula-preview-graph','calculation-contract','calculation-model','table-data','period-return-preview','date-selection','period-performance']:
        contrat.add_script_tag(url='/static/js/atelier/'+name+'.js')
    return contrat

def calc(page,expr,cells=None):
    return page.evaluate('([e,c])=>DeckMaker.formulaPreview.calculate(e,r=>c[r.address],{functions:true})',[expr,cells or {}])

@pytest.mark.parametrize('expression,expected',[
    ('=SOMME(1;2;3)',6),('=MOYENNE(2;4)',3),('=MIN(-2;0;3)',-2),('=MAX(-2;0;3)',3),
    ('=NB(1;"texte";FAUX;0)',2),('=ABS(-25)',25),('=ARRONDI(2,675;2)',2.68),('=ARRONDI(-2,5;0)',-3),
    ('=ARRONDI(125;-1)',130),('=SI(1=1;7;1/0)',7),('=SIERREUR(1/0;9)',9),
    ('=PERF(110;100)',.1),('=PERF(95;100)',-.05),('=PERF(0;100)',-1),('=PERF(100;100)',0),
    ('=SI(3>=2;VRAI;FAUX)',True),('=SI(1<>2;"oui";"non")','oui'),
])
def test_signatures_and_decimal_oracles(engine,expression,expected):
    r=calc(engine,expression);assert r['ok'],r
    got=r['value']['number']
    if type(expected) in (int,float):assert abs(Decimal(str(got))-Decimal(str(expected)))<=Decimal('1e-13')
    else:assert got==expected

def test_ranges_blank_text_numeric_text_and_dimensions(engine):
    values={'A1':2,'A2':None,'A3':4,'B1':3,'B2':'texte','B3':False}
    assert calc(engine,'=MOYENNE(A1:A3)',values)['value']['number']==3
    assert calc(engine,'=SOMME(B1:B3)',values)['value']['number']==3
    assert calc(engine,'=NB(A1:B3)',values)['value']['number']==3
    assert calc(engine,'=SOMME(A1:B3)',dict(values,B2='105,25'))['error']['kind']=='TYPE'
    assert calc(engine,'=SOMME(A1:B3)',dict(values,B2='1 234,5'))['error']['kind']=='TYPE'
    assert calc(engine,'=SOMME(A1:B3)',dict(values,B2='1e3'))['error']['kind']=='TYPE'
    assert calc(engine,'=SOMMEPROD(A1:A2;B1:B2)',{'A1':1,'A2':2,'B1':3,'B2':4})['value']['number']==11
    assert calc(engine,'=SOMMEPROD(A1:A3;B1:B2)',values)['error']['kind']=='TYPE'

@pytest.mark.parametrize('expr,kind',[('=PERF(105;0)','DOMAIN'),('=PERF(105;-1)','DOMAIN'),('=PERF(-1;100)','DOMAIN'),
    ('=MIN(A1:A2)','EMPTY'),('=MOYENNE(A1:A2)','DIVISION'),('=ABS("1")','TYPE'),('=PERF_SOURCE("1M")','SOURCE'),
    ('=window.fetch("x")','NAME'),('=SOMME(A1:XFD1048576)','LIMIT')])
def test_errors(engine,expr,kind):
    r=calc(engine,expr,{'A1':None,'A2':None});assert not r['ok'] and r['error']['kind']==kind,r

def test_functions_graph_static_cycle_and_chain(engine):
    r=engine.evaluate("()=>DeckMaker.formulaPreviewGraph.calculate({C1:'=PERF(B1;A1)',C2:'=ARRONDI(C1*100;2)'},r=>({A1:100,B1:110})[r.address],{functions:true})")
    assert r['results']['C2']['value']['number']==10
    c=engine.evaluate("()=>DeckMaker.formulaPreviewGraph.calculate({C1:'=SI(FAUX;C1;7)'},()=>0,{functions:true})")
    assert c['results']['C1']['error']['kind']=='CYCLE'

def test_model_rewrites_structural_addresses_and_recomputes(engine):
    result=engine.evaluate("""()=>{
      window.TRAME_CALCULATION_CAPABILITIES={contract:'trame-calc-1'};
      const M=DeckMaker.calculationModel,e={elementId:'calc',kind:'table',bindings:[],style:{showHeader:false},content:{columns:['a','b','c'].map(columnKey=>({columnKey})),rows:[
        {rowKey:'r1',cells:{a:{value:100,bindingId:null},b:{value:110,bindingId:null},c:{value:null,bindingId:null,formula:M.formula('=PERF(B1;A1)')}}},
        {rowKey:'r2',cells:{a:{value:200,bindingId:null},b:{value:230,bindingId:null},c:{value:null,bindingId:null}}}]}};
      const p={slides:[{elements:[e]}],reportingDate:'2026-08-31'};
      M.normalize(null,p);const before=structuredClone(p);
      e.content.rows.unshift({rowKey:'new',cells:{a:{value:1,bindingId:null},b:{value:2,bindingId:null},c:{value:null,bindingId:null}}});
      M.normalize(before,p);return {cell:e.content.rows[1].cells.c,shift:M.shift('=$A$1+$B1+C$2',1,1),marker:p.calculationContract};
    }""")
    assert result['cell']['formula']['expr']=='=PERF(B2;A2)'
    assert abs(result['cell']['value']-.1)<1e-14
    assert result['shift']=='=$A$1+$B2+D$2' and result['marker']=='trame-calc-1'

def test_deleted_range_endpoint_contracts_and_deleted_reference_is_explicit(engine):
    result=engine.evaluate("""()=>{
      window.TRAME_CALCULATION_CAPABILITIES={contract:'trame-calc-1'};
      const M=DeckMaker.calculationModel,e={elementId:'calc',kind:'table',bindings:[],style:{showHeader:false},content:{columns:[{columnKey:'a'},{columnKey:'b'}],rows:[
        {rowKey:'r1',cells:{a:{value:10,bindingId:null},b:{value:null,bindingId:null}}},
        {rowKey:'r2',cells:{a:{value:20,bindingId:null},b:{value:null,bindingId:null,formula:M.formula('=SOMME(A1:A2)')}}},
        {rowKey:'r3',cells:{a:{value:30,bindingId:null},b:{value:null,bindingId:null,formula:M.formula('=A1+1')}}}]}};
      const p={slides:[{elements:[e]}]};M.normalize(null,p);const before=structuredClone(p);e.content.rows.shift();M.normalize(before,p);
      return e.content.rows.map(r=>r.cells.b);
    }""")
    assert result[0]['formula']['expr']=='=SOMME(A1:A1)' and result[0]['value']==20
    assert result[1]['formula']['error']=='#REF!' and result[1]['value'] is None
