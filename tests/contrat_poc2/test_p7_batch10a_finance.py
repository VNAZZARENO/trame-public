"""Batch 10A : oracles indépendants, exemples métier et erreurs explicites."""
import math
from decimal import Decimal, localcontext
import pytest
from fractions import Fraction
from test_p6_batch05_source import sample

SCRIPTS=['formula-preview','formula-functions','formula-preview-graph','calculation-contract','calculation-model',
         'table-data','period-return-preview','date-selection','period-performance','formula-source']

@pytest.fixture(scope='module')
def engine(contrat):
    for name in SCRIPTS:contrat.add_script_tag(url='/static/js/atelier/'+name+'.js')
    contrat.evaluate("window.TRAME_CALCULATION_CAPABILITIES={contract:'trame-calc-1',formulaSources:'trame-source-1'}")
    return contrat

def calc(engine,expression,cells=None,formats=None):
    return engine.evaluate('''([e,c,f])=>DeckMaker.formulaPreview.calculate(e,r=>c[r.address],
      {functions:true,format:r=>f[r.address]||null})''',[expression,cells or {},formats or {}])

def number(engine,expression,cells=None,formats=None):
    r=calc(engine,expression,cells,formats);assert r['ok'],r
    return r['value']['number']

def annual_oracle(fin,debut,jours):
    with localcontext() as ctx:
        ctx.prec=90
        return (Decimal.from_float(float(fin))/Decimal.from_float(float(debut)))**(Decimal(365)/Decimal.from_float(float(jours)))-1

def test_example_ytd(engine):
    p=sample('YTD');p['slides'][0]['elements'][0]['content']['rows'][0]['cells']['c1']['formula']['expr']='=PERF_YTD()'
    got=engine.evaluate('''p=>{DeckMaker.calculationModel.recalculate(p.slides[0].elements[0],p.reportingDate);return p;}''',p)
    cell=got['slides'][0]['elements'][0]['content']['rows'][0]['cells']['c1']
    assert cell['formula']['state']=='valid',cell
    assert abs(Decimal(str(cell['value']))-Decimal('0.1'))<Decimal('1e-15')

def test_example_annual(engine):
    assert abs(number(engine,'=PERF_ANNUALISEE(121;100;730)')-.1)<1e-15

def test_example_volatility(engine):
    assert abs(number(engine,'=VOLATILITE(A1:A2;12)',{'A1':.1,'A2':.2})-math.sqrt(.06))<1e-15

def test_example_drawdown(engine):
    assert number(engine,'=MAX_DRAWDOWN(A1:A3)',{'A1':100,'A2':120,'A3':90})==-.25

def test_example_compound(engine):
    assert abs(number(engine,'=PERF_CUMULEE(A1:A2)',{'A1':.1,'A2':-.1})+.01)<1e-15

@pytest.mark.parametrize('fin,debut,jours',[(105,100,365),(95,100,365),(121,100,730),(81,100,730),
    (110,100,30),(90,100,30),(100,100,1),(0,100,365),(100,100,366),(104,100,366),
    (1e300,1e-300,730),(1e-300,1e300,730),(1e12+1,1e12,30),(1,1e-300,3650),(1e-300,1,3650)])
def test_annual_decimal_oracle(engine,fin,debut,jours):
    got=number(engine,'=PERF_ANNUALISEE(A1;A2;A3)',{'A1':fin,'A2':debut,'A3':jours})
    expected=annual_oracle(fin,debut,jours)
    # Transcendantales et exposants extrêmes : borne relative explicite, pas l'arrondi de l'affichage.
    tolerance=max(abs(expected)*Decimal('3e-13'),Decimal.from_float(32*math.ulp(float(expected))))
    assert abs(Decimal.from_float(got)-expected)<=tolerance,(got,str(expected),str(tolerance))

@pytest.mark.parametrize('expr,cells,kind',[
    ('=PERF_ANNUALISEE(1;0;365)',{},'DOMAIN'),('=PERF_ANNUALISEE(1;-1;365)',{},'DOMAIN'),
    ('=PERF_ANNUALISEE(-1;1;365)',{},'DOMAIN'),('=PERF_ANNUALISEE(1;1;0)',{},'DOMAIN'),
    ('=PERF_ANNUALISEE(1;1;-1)',{},'DOMAIN'),('=PERF_ANNUALISEE(2;1;0,1)',{},'DOMAIN'),
    ('=PERF_ANNUALISEE(A1;1;365)',{'A1':None},'EMPTY'),('=PERF_ANNUALISEE(A1;1;365)',{'A1':'2'},'TYPE'),
    ('=PERF_ANNUALISEE(VRAI;1;365)',{},'TYPE'),('=PERF_ANNUALISEE(A1:A2;1;365)',{'A1':1,'A2':2},'TYPE'),
    ('=PERF_ANNUALISEE(1;1)',{},'TYPE'),('=PERF_ANNUALISEE(1;1;365;252)',{},'TYPE'),
    ('=PERF_YTD(1)',{},'TYPE'),('=PERF_YTD()',{},'SOURCE')])
def test_established_errors(engine,expr,cells,kind):
    result=calc(engine,expr,cells);assert not result['ok'] and result['error']['kind']==kind,result

@pytest.mark.parametrize('mutation',['missing','wrong_period','future','stale','disabled'])
def test_ytd_uses_exact_source_contract_without_network(engine,mutation):
    p=sample('YTD');e=p['slides'][0]['elements'][0];cell=e['content']['rows'][0]['cells']['c1'];cell['formula']['expr']='=PERF_YTD()'
    if mutation=='missing':e['bindings']=[]
    if mutation=='wrong_period':e['bindings'][0]['performance']['period']='1M'
    if mutation=='future':e['bindings'][0]['performance']['end']['observed']='2026-09-01'
    if mutation=='stale':e['bindings'][0]['performance']['start']['observed']='2025-11-01'
    r=engine.evaluate('''([p,disabled])=>{let calls=0;const fetch0=window.fetch,cap=window.TRAME_CALCULATION_CAPABILITIES;
      window.fetch=()=>{calls++;throw Error('Network forbidden')};if(disabled)window.TRAME_CALCULATION_CAPABILITIES={contract:'trame-calc-1'};
      try{DeckMaker.calculationModel.recalculate(p.slides[0].elements[0],p.reportingDate);return {p,calls};}
      finally{window.fetch=fetch0;window.TRAME_CALCULATION_CAPABILITIES=cap;}}''',[p,mutation=='disabled'])
    c=r['p']['slides'][0]['elements'][0]['content']['rows'][0]['cells']['c1']
    assert c['value'] is None and c['formula']['error']=='#SOURCE!' and r['calls']==0

def test_ytd_alias_period_and_explicit_period_change(engine):
    result=engine.evaluate('''()=>{const S=DeckMaker.formulaSource;return {
      period:S.period('=PERF_YTD()*2'),mixed:S.period('=PERF_YTD()+PERF_SOURCE("1M")'),
      unchanged:S.withPeriod('=PERF_YTD()','YTD'),changed:S.withPeriod('=PERF_YTD()','1M'),
      literal:S.withPeriod('=SI(VRAI;PERF_YTD();"PERF_YTD()")','3M')};}''')
    assert result=={'period':'YTD','mixed':None,'unchanged':'=PERF_YTD()',
        'changed':'=PERF_SOURCE("1M")','literal':'=SI(VRAI;PERF_SOURCE("3M");"PERF_YTD()")'}

def column(xs):return {'A'+str(i+1):x for i,x in enumerate(xs)}

VOL_SERIES=[[.1,.2],[-.1,0,.1],[0,0],[5e-324,0],[1e-300,-1e-300],
            [1e300,-1e300],[1e100,math.nextafter(1e100,math.inf),1e100],[-2,4,.01]]

@pytest.mark.parametrize('factor',[1,12,252,260,365,.5,1e-300,1e300])
@pytest.mark.parametrize('xs',VOL_SERIES)
def test_volatility_fraction_variance_oracle(engine,xs,factor):
    # Fraction pour moyenne et variance exactes ; seul le calcul racine est en Decimal.
    exact=[Fraction(v) for v in xs];mean=sum(exact)/len(exact)
    variance=sum((v-mean)**2 for v in exact)/(len(exact)-1)
    with localcontext() as ctx:
        ctx.prec=90
        expected=(Decimal(variance.numerator)/Decimal(variance.denominator)*Decimal.from_float(float(factor))).sqrt()
    result=calc(engine,'=VOLATILITE(A1:A'+str(len(xs))+';B1)',dict(column(xs),B1=factor))
    if variance*Fraction(factor)>Fraction(float.fromhex('0x1.fffffffffffffp+1023'))**2:
        assert not result['ok'] and result['error']['kind']=='DOMAIN',result
    else:
        assert result['ok'],result
        target=float(expected);got=result['value']['number']
        tolerance=(2 if abs(target)<float.fromhex('0x1p-1022') else 16)*math.ulp(target)
        assert abs(got-target)<=tolerance,(xs,factor,got,target,tolerance)

DD_SERIES=[[100,120,90],[100,120,90,110],[100,90,120],[100,120,90,130,80],
           [100,0,120],[1],[1,1,1],[100,90,80],[100,110,120],
           [1e-300,2e-300,1e-300],[1e300,math.nextafter(1e300,math.inf),1e300],[1e308,5e-324,1e308]]

@pytest.mark.parametrize('xs',DD_SERIES)
def test_drawdown_all_peak_trough_pairs_oracle(engine,xs):
    # Algorithme distinct : toutes les paires sommet antérieur / creux, pas un maximum courant.
    losses=[Fraction(xs[j])/Fraction(xs[i])-1 for i in range(len(xs)) if xs[i]>0 for j in range(i,len(xs))]
    expected=float(min([Fraction(0)]+losses))
    got=number(engine,'=MAX_DRAWDOWN(A1:A'+str(len(xs))+')',column(xs))
    assert got<=0 and abs(got-expected)<=4*math.ulp(expected),(got,expected)

CUM_SERIES=[[.1,-.1],[.05,.05,.05],[.1,-1,.5],[0,0,0],[1e-20]*20,[.0001]*128,
            [-.9999999999999999]*3,[1e308,1e308]+[-.99]*160,[1e308,1e308],
            [float.fromhex('0x1.fffffffffffffp+1023')],[.1],[-1],[-.1],[1e-8,-1e-8]]

@pytest.mark.parametrize('xs',CUM_SERIES)
def test_compound_exact_fraction_product_oracle(engine,xs):
    product=Fraction(1)
    for value in xs:product*=1+Fraction(value)
    exact=product-1
    with localcontext() as ctx:
        ctx.prec=100
        expected=Decimal(exact.numerator)/Decimal(exact.denominator)
    result=calc(engine,'=PERF_CUMULEE(A1:A'+str(len(xs))+')',column(xs))
    if exact>Fraction(float.fromhex('0x1.fffffffffffffp+1023')):
        assert not result['ok'] and result['error']['kind']=='DOMAIN',result
        return
    assert result['ok'],result
    got=result['value']['number'];target=float(expected)
    if -1 in xs or len(xs)==1:
        assert got==target
    else:
        # Conditionnement de log/exp : erreur liée à la somme des modules des log1p, pas un seuil absolu universel.
        budget=8*math.ulp(1.0)*sum(abs(math.log1p(v)) for v in xs)
        bound=abs(1+target)*budget+4*math.ulp(target)
        assert abs(got-target)<=bound,(got,target,bound)
        if all(v>0 for v in xs):assert got>0

@pytest.mark.parametrize('name',['VOLATILITE','MAX_DRAWDOWN','PERF_CUMULEE'])
@pytest.mark.parametrize('bad,kind',[(None,'EMPTY'),('','EMPTY'),('0.1','TYPE'),('texte','TYPE'),(True,'TYPE'),(math.inf,'DOMAIN'),(math.nan,'DOMAIN')])
def test_no_observation_is_silently_dropped(engine,name,bad,kind):
    suffix=';12' if name=='VOLATILITE' else ''
    result=calc(engine,'='+name+'(A1:A3'+suffix+')',{'A1':100 if name=='MAX_DRAWDOWN' else .1,'A2':bad,'A3':.2})
    assert not result['ok'] and result['error']['kind']==kind,result

@pytest.mark.parametrize('name',['VOLATILITE','MAX_DRAWDOWN','PERF_CUMULEE'])
def test_chronological_vector_and_range_limits(engine,name):
    suffix=';12' if name=='VOLATILITE' else ''
    r=calc(engine,'='+name+'(A1:B2'+suffix+')',{'A1':1,'A2':2,'B1':3,'B2':4})
    assert not r['ok'] and r['error']['kind']=='TYPE',r
    too_large=calc(engine,'='+name+'(A1:A1025'+suffix+')',{})
    assert not too_large['ok'] and too_large['error']['kind']=='LIMIT',too_large
    vertical=number(engine,'='+name+'(A1:A3'+suffix+')',{'A1':1,'A2':2,'A3':.5})
    horizontal=number(engine,'='+name+'(A1:C1'+suffix+')',{'A1':1,'B1':2,'C1':.5})
    assert vertical==horizontal

@pytest.mark.parametrize('expression,cells,kind',[
    ('=VOLATILITE(A1:A1;260)',{'A1':.1},'DIVISION'),('=VOLATILITE(A1:A2)',{'A1':.1,'A2':.2},'TYPE'),
    ('=VOLATILITE(A1:A2;0)',{'A1':.1,'A2':.2},'DOMAIN'),('=VOLATILITE(A1:A2;-1)',{'A1':.1,'A2':.2},'DOMAIN'),
    ('=VOLATILITE(A1:A2;"260")',{'A1':.1,'A2':.2},'TYPE'),('=VOLATILITE(A1:A2;VRAI)',{'A1':.1,'A2':.2},'TYPE'),
    ('=VOLATILITE(A1:A2;B1)',{'A1':.1,'A2':.2,'B1':math.inf},'DOMAIN'),
    ('=MAX_DRAWDOWN(A1:A2)',{'A1':0,'A2':100},'DOMAIN'),('=MAX_DRAWDOWN(A1:A2)',{'A1':100,'A2':-1},'DOMAIN'),
    ('=PERF_CUMULEE(A1:A2)',{'A1':-.1,'A2':-1.01},'DOMAIN'),
    ('=PERF_CUMULEE(A1:A2)',{'A1':-1,'A2':None},'EMPTY'),
    ('=PERF_CUMULEE(A1:A2)',{'A1':-1,'A2':-2},'DOMAIN'),
    ('=PERF_CUMULEE(.1)',{},'TYPE'),('=MAX_DRAWDOWN(100;120;90)',{},'TYPE')])
def test_series_domains_and_explicit_frequency(engine,expression,cells,kind):
    result=calc(engine,expression,cells);assert not result['ok'] and result['error']['kind']==kind,result

@pytest.mark.parametrize('name',['VOLATILITE','PERF_CUMULEE'])
@pytest.mark.parametrize('format',[{'kind':'percent'},{'kind':'currency','currency':'EUR'},{'kind':'bps'},{'kind':'date'}])
def test_returns_unit_guard_rejects_legacy_points_and_other_units(engine,name,format):
    suffix=';12' if name=='VOLATILITE' else ''
    result=calc(engine,'='+name+'(A1:A2'+suffix+')',{'A1':4.35,'A2':.05},{'A1':format})
    assert not result['ok'] and result['error']['kind']=='TYPE',result
    if format['kind']=='percent':assert 'points' in result['error']['message'] and '100' in result['error']['message']

@pytest.mark.parametrize('name',['VOLATILITE','PERF_CUMULEE'])
def test_fraction_metadata_is_accepted_without_conversion(engine,name):
    suffix=';260' if name=='VOLATILITE' else ''
    expression='='+name+'(A1:A2'+suffix+')';values={'A1':.0435,'A2':.05}
    plain=number(engine,expression,values)
    fraction=number(engine,expression,values,{'A1':{'kind':'percent','percentBasis':'fraction'}})
    assert plain==fraction and values['A1']==.0435

def test_levels_units_and_currency_are_explicit(engine):
    for expression in ['=MAX_DRAWDOWN(A1:A2)','=PERF_ANNUALISEE(A2;A1;365)']:
        for formats in [{'A1':{'kind':'percent','percentBasis':'fraction'}},
                        {'A1':{'kind':'currency','currency':'EUR'},'A2':{'kind':'currency','currency':'USD'}}]:
            result=calc(engine,expression,{'A1':100,'A2':90},formats)
            assert not result['ok'] and result['error']['kind']=='TYPE',result
        assert number(engine,expression,{'A1':100,'A2':90},{'A1':{'kind':'currency','currency':'EUR'},'A2':{'kind':'currency','currency':'EUR'}})<0

def test_financial_graph_recalculation_cycles_and_formula_errors(engine):
    r=engine.evaluate('''()=>{
      const G=DeckMaker.formulaPreviewGraph,formulas={B1:'=PERF_CUMULEE($A$1:A$3)',B2:'=VOLATILITE(A1:A3;C1)',B3:'=B1+B2'};
      const one=G.calculate(formulas,r=>({A1:.1,A2:.2,A3:-.1,C1:12})[r.address],{functions:true});
      const two=G.calculate(formulas,r=>({A1:.3,A2:.2,A3:-.1,C1:260})[r.address],{functions:true});
      const cycle=G.calculate({A1:'=B1',B1:'=PERF_CUMULEE(A1:A2)'},()=>.1,{functions:true});
      const upstream=G.calculate({A1:'=1/0',B1:'=MAX_DRAWDOWN(A1:A2)'},()=>100,{functions:true});
      return {one,two,cycle,upstream};}''')
    assert r['one']['results']['B3']['ok'] and r['two']['results']['B3']['ok']
    assert r['one']['results']['B3']['value']['number']!=r['two']['results']['B3']['value']['number']
    assert set(r['one']['dependencies']['B2'])=={'A1','A2','A3','C1'}
    assert r['cycle']['results']['B1']['error']['kind']=='CYCLE'
    assert r['upstream']['results']['B1']['error']['kind']=='DIVISION'

def test_format_change_recalculates_without_changing_raw_values(engine):
    r=engine.evaluate('''()=>{
      const M=DeckMaker.calculationModel,e={elementId:'t',kind:'table',bindings:[],style:{showHeader:false,cellStyles:{}},
        content:{columns:[{columnKey:'a'},{columnKey:'b'}],rows:[{rowKey:'r1',cells:{a:{value:.0435,bindingId:null},b:{value:null,bindingId:null,formula:M.formula('=PERF_CUMULEE(A1:A2)')}}},{rowKey:'r2',cells:{a:{value:.05,bindingId:null},b:{value:null,bindingId:null}}}]}};
      const p={slides:[{elements:[e]}]};M.normalize(null,p);const valid=structuredClone(e.content.rows[0].cells.b);
      let before=structuredClone(p);e.style.cellStyles.r1={a:{format:{kind:'percent',decimals:2,currency:null}}};M.normalize(before,p);
      const points=structuredClone(e.content.rows[0].cells.b);before=structuredClone(p);
      e.style.cellStyles.r1.a.format.percentBasis='fraction';M.normalize(before,p);
      return {valid,points,fraction:e.content.rows[0].cells.b,raw:e.content.rows[0].cells.a.value};}''')
    assert r['valid']['formula']['state']=='valid' and r['points']['value'] is None and r['points']['formula']['error']=='#VALEUR!'
    assert r['fraction']['value']==r['valid']['value'] and r['raw']==.0435

def test_all_financial_functions_registered(engine):
    names=engine.evaluate('()=>DeckMaker.formulaFunctions.names')
    family={'PERF_YTD','PERF_ANNUALISEE','RENDEMENT_LOG','VOLATILITE','SHARPE','MAX_DRAWDOWN',
            'CORRELATION','COVARIANCE','BETA','VARIATION','MOYENNE_PONDEREE','PERF_CUMULEE'}
    assert family.issubset(names) and len(names)==35 and len(set(names))==35  # Cloture 10B : 12 financieres.

@pytest.mark.parametrize('xs,factor',[
    ([.1,.2],5e-324),([1e308,-1e308],5e-324),
    ([5e-324,0],float.fromhex('0x1.fffffffffffffp+1023')),
    ([.1,.2],float.fromhex('0x1.fffffffffffffp+1023'))])
def test_extreme_positive_factors_are_not_a_closed_whitelist(engine,xs,factor):
    test_volatility_fraction_variance_oracle(engine,xs,factor)
