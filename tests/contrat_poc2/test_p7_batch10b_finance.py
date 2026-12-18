"""P7-10B : oracles rationnels/Decimal indépendants du moteur JavaScript."""
import math
from decimal import Decimal, localcontext
from fractions import Fraction
import pytest
from test_p7_batch10a_finance import engine, calc, number  # noqa: F401

NAMES=['SHARPE','CORRELATION','COVARIANCE','BETA','MOYENNE_PONDEREE']

def cells(a,b=None):
    return dict({'A'+str(i+1):v for i,v in enumerate(a)},**{'B'+str(i+1):v for i,v in enumerate(b or [])})

def exact(a,b):
    a=list(map(Fraction,a));b=list(map(Fraction,b));n=len(a)
    ma=sum(a)/n;mb=sum(b)/n
    return ma,sum((x-ma)**2 for x in a)/(n-1),sum((y-mb)**2 for y in b)/(n-1),sum((x-ma)*(y-mb) for x,y in zip(a,b))/(n-1)

def dec(x):
    x=Fraction(x);return Decimal(x.numerator)/Decimal(x.denominator)

def oracle(name,a,b=None,rf=0,factor=12):
    with localcontext() as ctx:
        ctx.prec=750  # Inclut les taux périodiques inférieurs au plus petit double.
        if name=='MOYENNE_PONDEREE':return dec(sum(Fraction(x)*Fraction(w) for x,w in zip(a,b)))
        mean,va,vb,cov=exact(a,b or a)
        if name=='COVARIANCE':return dec(cov)
        if name=='BETA':return dec(cov/vb)
        if name=='CORRELATION':return dec(cov)/(dec(va)*dec(vb)).sqrt()
        periodic=(dec(1)+dec(rf))**(dec(1)/dec(factor))-1
        return (dec(mean)-periodic)/dec(va).sqrt()*dec(factor).sqrt()

def close(got,want):
    # 64 ulp + 3e-14 relatif pour racines/transcendantales ; plancher sous-normal de 2 ulp.
    target=float(want)
    ulps=2 if abs(target)<float.fromhex('0x1p-1022') else 64
    bound=max(abs(want)*Decimal('3e-14'),Decimal.from_float(ulps*math.ulp(target)))
    assert abs(Decimal.from_float(got)-want)<=bound,(got,str(want),str(bound))

@pytest.mark.parametrize('name',NAMES)
def test_business_examples(engine,name):
    a=[.01,.02,.04];b=[.02,.04,.08]
    if name=='MOYENNE_PONDEREE':a=[10,20,30];b=[.2,.3,.5]
    expr='='+name+'(A1:A3;'+('0;12' if name=='SHARPE' else 'B1:B3')+')'
    close(number(engine,expr,cells(a,b)),oracle(name,a,b))

PAIRS=[([.01,.02,.04],[.02,.04,.08]),([.01,.02,.04],[-.02,-.04,-.08]),
    ([-1,0,1],[1,-2,1]),([.1,.1,.1],[.2,.3,.4]),([0,1],[0,2]),
    ([1e300,-1e300],[1e-300,-1e-300]),([1e-300,-1e-300],[2e-300,-2e-300]),
    ([1e300,math.nextafter(1e300,math.inf),1e300],[1e300,1e300,math.nextafter(1e300,math.inf)]),
    ([5e-324,0,-5e-324],[0,5e-324,-5e-324]),([1e300,-1e300,1e-300],[1e300,1e300,-1e-300]),
    ([.01,-.02,.03,.05],[-.04,.02,.01,.03])]

@pytest.mark.parametrize('name',['CORRELATION','COVARIANCE','BETA'])
@pytest.mark.parametrize('a,b',PAIRS)
def test_exact_pair_oracles(engine,name,a,b):
    _,va,vb,cov=exact(a,b)
    expr='='+name+f'(A1:A{len(a)};B1:B{len(b)})'
    if name=='CORRELATION' and (not va or not vb) or name=='BETA' and not vb:
        r=calc(engine,expr,cells(a,b));assert not r['ok'] and r['error']['kind']=='DIVISION';return
    want=oracle(name,a,b)
    if abs(want)>Decimal.from_float(float.fromhex('0x1.fffffffffffffp1023')):
        r=calc(engine,expr,cells(a,b));assert not r['ok'] and r['error']['kind']=='DOMAIN';return
    got=number(engine,expr,cells(a,b));close(got,want)
    if name=='COVARIANCE':assert got==float(cov)
    if name=='BETA':assert got==float(cov/vb)
    if name=='CORRELATION':assert -1<=got<=1
    if name in ['CORRELATION','COVARIANCE']:
        assert got==number(engine,'='+name+f'(B1:B{len(b)};A1:A{len(a)})',cells(a,b))

@pytest.mark.parametrize('rf', [0,.05,-.02,-1,1e-300])
@pytest.mark.parametrize('factor',[1,12,252,260,.5,1e300,5e-324])
def test_sharpe_effective_rate_oracle(engine,rf,factor):
    a=[.01,-.02,.03,.05]
    if factor==5e-324 and rf>0:
        r=calc(engine,'=SHARPE(A1:A4;B1;B2)',cells(a,[rf,factor]));assert not r['ok'] and r['error']['kind']=='DOMAIN';return
    close(number(engine,'=SHARPE(A1:A4;B1;B2)',cells(a,[rf,factor])),oracle('SHARPE',a,rf=rf,factor=factor))

@pytest.mark.parametrize('a,rf,factor',[
    ([1e-300,-1e-300],1e-300,1e300),([1e300,-1e300],0,260),
    ([5e-324,0],0,260),([-1e300,1e300],-1,1e-300),
    ([1e300,math.nextafter(1e300,math.inf)],0,1e300),
    ([-.02,-.03,-.01],.04,12),([.01,.02],.05,1)])
def test_sharpe_extremes_and_negative(engine,a,rf,factor):
    want=oracle('SHARPE',a,rf=rf,factor=factor)
    r=calc(engine,f'=SHARPE(A1:A{len(a)};B1;B2)',cells(a,[rf,factor]))
    if abs(want)>Decimal.from_float(float.fromhex('0x1.fffffffffffffp1023')):
        assert not r['ok'] and r['error']['kind']=='DOMAIN'
    else:assert r['ok'],r;close(r['value']['number'],want)

@pytest.mark.parametrize('a,w',[
    ([10,20,30],[.2,.3,.5]),([-10,20],[0,1]),([1],[1]),
    ([1e308,1e308],[.5,.5]),([1e308,-1e308,1e-300],[.25,.25,.5]),
    ([5e-324,5e-324],[.5,.5]),([10,20,30],[.2,.3,.5000000000000002]),
    ([1e308,-1e308,1],[.5,.5,0]),([0,0],[.2,.8])])
def test_weighted_exact_product_oracle(engine,a,w):
    got=number(engine,f'=MOYENNE_PONDEREE(A1:A{len(a)};B1:B{len(w)})',cells(a,w))
    assert got==float(oracle('MOYENNE_PONDEREE',a,w))

@pytest.mark.parametrize('name',NAMES)
@pytest.mark.parametrize('bad',[None,'','0.02','texte',True,math.inf,math.nan])
def test_invalid_observation_never_dropped(engine,name,bad):
    data=cells([.01,bad,.03],[.2,.3,.5])
    expr='='+name+'(A1:A3;'+('0;12' if name=='SHARPE' else 'B1:B3')+')'
    r=calc(engine,expr,data);assert not r['ok'] and r['error']['kind'] in ['EMPTY','TYPE','DOMAIN'],r

@pytest.mark.parametrize('expr,data,kind',[
    ('=SHARPE(A1:A1;0;12)',cells([.1]),'DIVISION'),
    ('=SHARPE(A1:A2;0;12)',cells([.1,.1]),'DIVISION'),
    ('=SHARPE(A1:A2;-1,01;12)',cells([.1,.2]),'DOMAIN'),
    ('=SHARPE(A1:A2;0;0)',cells([.1,.2]),'DOMAIN'),
    ('=SHARPE(A1:A2;0;-12)',cells([.1,.2]),'DOMAIN'),
    ('=SHARPE(A1:A2;"0";12)',cells([.1,.2]),'TYPE'),
    ('=SHARPE(A1:A2;0;"12")',cells([.1,.2]),'TYPE'),
    ('=SHARPE(A1:A2;12)',cells([.1,.2]),'TYPE'),
    ('=BETA(A1:A2;B1:B2)',cells([.1,.2],[.1,.1]),'DIVISION'),
    ('=CORRELATION(A1:A2;B1:B2)',cells([.1,.2],[.1,.1]),'DIVISION'),
    ('=COVARIANCE(A1:A1;B1:B1)',cells([.1],[.2]),'DIVISION'),
    ('=MOYENNE_PONDEREE(A1:A2;B1:B2)',cells([10,20],[20,80]),'DOMAIN'),
    ('=MOYENNE_PONDEREE(A1:A2;B1:B2)',cells([10,20],[-.1,1.1]),'DOMAIN'),
    ('=MOYENNE_PONDEREE(A1:A2;B1:B2)',cells([10,20],[0,0]),'DOMAIN'),
    ('=MOYENNE_PONDEREE(A1:A2;B1:B2)',cells([10,20],[.4,.5]),'DOMAIN'),
    ('=MOYENNE_PONDEREE(A1:A2;B1:B2)',cells([10,20],[.5,.500000000000004]),'DOMAIN'),
    ('=MOYENNE_PONDEREE(A1:A2;B1:B2)',cells([10,20],[1,'0']),'TYPE'),
    ('=MOYENNE_PONDEREE(A1:A2;B1:B2;1)',cells([10,20],[.5,.5]),'TYPE'),
    ('=BETA(A1:A2;B1:B3)',cells([.1,.2],[.1,.2,.3]),'TYPE'),
    ('=COVARIANCE(A1:A2;B1:B3)',cells([.1,.2],[.1,.2,.3]),'TYPE'),
    ('=CORRELATION(A1:A2;B1:B3)',cells([.1,.2],[.1,.2,.3]),'TYPE'),
    ('=MOYENNE_PONDEREE(A1:A2;B1:B3)',cells([.1,.2],[.1,.2,.7]),'TYPE'),
    ('=CORRELATION(A1:B2;C1:C4)',cells([.1,.2],[.1,.2]),'TYPE'),
    ('=COVARIANCE(A1:A1025;B1:B1025)',{},'LIMIT'),
    ('=BETA(A1;B1)',cells([.1],[.2]),'TYPE'),
    ('=MOYENNE_PONDEREE(A1:A2;B1:B2)',cells([float.fromhex('0x1.fffffffffffffp1023')]*2,[1,1e-15]),'DOMAIN'),
])
def test_domains_and_shapes(engine,expr,data,kind):
    r=calc(engine,expr,data);assert not r['ok'] and r['error']['kind']==kind,r

@pytest.mark.parametrize('name',NAMES)
@pytest.mark.parametrize('format',[{'kind':'percent'},{'kind':'currency','currency':'EUR'},{'kind':'bps'},{'kind':'date'}])
def test_return_and_weight_units(engine,name,format):
    expr='='+name+'(A1:A3;'+('0;12' if name=='SHARPE' else 'B1:B3')+')'
    fmt={'A1':format} if name!='MOYENNE_PONDEREE' else {'B1':format}
    r=calc(engine,expr,cells([.01,.02,.04],[.2,.3,.5]),fmt)
    assert not r['ok'] and r['error']['kind']=='TYPE',r

def test_weighted_units_and_no_normalization(engine):
    expr='=MOYENNE_PONDEREE(A1:A2;B1:B2)';data=cells([10,20],[.25,.75])
    for fmt in [{'kind':'currency','currency':'EUR'},{'kind':'percent','percentBasis':'fraction'},{'kind':'bps'}]:
        assert number(engine,expr,data,{'A1':fmt,'A2':fmt,'B1':{'kind':'percent','percentBasis':'fraction'}})==17.5
    for other in [{'kind':'currency','currency':'USD'},{'kind':'bps'},{'kind':'percent','percentBasis':'fraction'}]:
        r=calc(engine,expr,data,{'A1':{'kind':'currency','currency':'EUR'},'A2':other});assert not r['ok'] and r['error']['kind']=='TYPE'
    r=calc(engine,expr,data,{'A1':{'kind':'percent'}});assert not r['ok'] and r['error']['kind']=='TYPE'
    # Somme proche acceptée, produit brut conservé : pas de division par la somme.
    w=[.5,.500000000000001];data=cells([10,20],w)
    got=number(engine,expr,data);assert got==float(oracle('MOYENNE_PONDEREE',[10,20],w)) and got!=15

@pytest.mark.parametrize('name',NAMES)
def test_horizontal_vertical_dependencies_and_fraction_format(engine,name):
    a=[.01,.02,.04];b=[.2,.3,.5];data=cells(a,b)
    suffix='0;260' if name=='SHARPE' else 'B1:B3'
    expr='='+name+'($A$1:A$3;'+suffix+')'
    result=calc(engine,expr,data,{'A1':{'kind':'percent','percentBasis':'fraction'}})
    assert result['ok'] and set(result['value']['dependencies'])>={'A1','A2','A3'}
    horizontal={'A1':a[0],'B1':a[1],'C1':a[2],'A2':b[0],'B2':b[1],'C2':b[2]}
    suffix='0;260' if name=='SHARPE' else 'A2:C2'
    close(number(engine,'='+name+'(A1:C1;'+suffix+')',horizontal),Decimal.from_float(result['value']['number']))

def test_graph_error_recovery_cycles_and_all_35_functions(engine):
    r=engine.evaluate('''()=>{let c={A1:.01,A2:.02,A3:.04,B1:.2,B2:.3,B3:.5};
      const f={D1:'=SHARPE(A1:A3;0;12)',D2:'=CORRELATION(A1:A3;B1:B3)',D3:'=COVARIANCE(A1:A3;B1:B3)',
      D4:'=BETA(A1:A3;B1:B3)',D5:'=MOYENNE_PONDEREE(A1:A3;B1:B3)',E1:'=D1+D2+D3+D4+D5'};
      const go=()=>DeckMaker.formulaPreviewGraph.calculate(f,r=>c[r.address],{functions:true});
      const before=go();c.A2=null;const bad=go();c.A2=.03;const after=go();
      const cycle=DeckMaker.formulaPreviewGraph.calculate({D1:'=SHARPE(A1:A2;0;12)',A1:'=D1'},r=>c[r.address],{functions:true});
      return {before,bad,after,cycle,names:DeckMaker.formulaFunctions.names};}''')
    assert len(r['names'])==len(set(r['names']))==35 and set(NAMES)<=set(r['names'])
    assert r['before']['results']['E1']['ok'] and r['after']['results']['E1']['ok']
    assert r['before']['results']['E1']['value']['number']!=r['after']['results']['E1']['value']['number']
    assert not r['bad']['results']['E1']['ok'] and r['bad']['results']['E1']['error']['kind']=='EMPTY'
    assert not r['cycle']['results']['D1']['ok'] and r['cycle']['results']['D1']['error']['kind']=='CYCLE'

@pytest.mark.parametrize('name',NAMES)
@pytest.mark.parametrize('bad',[None,'0.3',True])
def test_second_range_invalid_and_zero_weight_does_not_hide_value(engine,name,bad):
    data=cells([.01,.02,.04],[.2,bad,.5])
    expr='='+name+'(A1:A3;'+('B1;12' if name=='SHARPE' else 'B1:B3')+')'
    if name=='SHARPE':data['B1']=bad
    r=calc(engine,expr,data);assert not r['ok'] and r['error']['kind'] in ['EMPTY','TYPE']
    data=cells([10,bad,30],[.5,0,.5])
    r=calc(engine,'=MOYENNE_PONDEREE(A1:A3;B1:B3)',data)
    assert not r['ok'] and r['error']['kind'] in ['EMPTY','TYPE']

@pytest.mark.parametrize('target',['rf','factor'])
@pytest.mark.parametrize('fmt',[{'kind':'currency','currency':'EUR'},{'kind':'date'},{'kind':'bps'},{'kind':'percent'}])
def test_sharpe_scalar_units(engine,target,fmt):
    r=calc(engine,'=SHARPE(A1:A3;B1;B2)',cells([.01,.02,.04],[.05,260]),{('B1' if target=='rf' else 'B2'):fmt})
    assert not r['ok'] and r['error']['kind']=='TYPE'

def test_full_reference_budget_and_positional_shift_are_explicit(engine):
    a=[(-1)**i*(i+1)/1000 for i in range(512)];b=[(-1)**i/100 for i in range(512)]
    result=calc(engine,'=COVARIANCE(A1:A512;B1:B512)',cells(a,b))
    assert result['ok'] and len(result['value']['dependencies'])==1024
    assert result['value']['number']==float(exact(a,b)[3])
    a=[.01,.02,.04];b=[.01,.02,.04,.08];data=cells(a,b)
    close(number(engine,'=BETA(A1:A3;B2:B4)',data),oracle('BETA',a,b[1:]))
    # Pas de dates dans les plages : aucune resynchronisation ou suppression inventée.
    assert number(engine,'=BETA(A1:A3;B2:B4)',data)==.5

@pytest.mark.parametrize('factor',[1,2,-1])
def test_beta_identity_double_and_opposite(engine,factor):
    benchmark=[.01,-.02,.04];asset=[factor*x for x in benchmark]
    assert number(engine,'=BETA(A1:A3;B1:B3)',cells(asset,benchmark))==factor
