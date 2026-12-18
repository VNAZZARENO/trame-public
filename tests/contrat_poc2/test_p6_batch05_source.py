"""PERF_SOURCE réutilise le calculateur, avec oracles Decimal et contrat symétrique."""
import copy
from decimal import Decimal
import pytest
from trame.calculations import errors

PERIOD_START={'1M':'2026-07-31','3M':'2026-05-31','6M':'2026-02-28','YTD':'2025-12-31','1A':'2025-08-31'}

def sample(period='1M',start=100,end=110):
    p={'calculationContract':'trame-calc-1','formulaSourceContract':'trame-source-1','reportingDate':'2026-08-31','slides':[{'elements':[]}]}
    e={'elementId':'synthetic-table','kind':'table','style':{'showHeader':False,'columnStyles':{}},
       'content':{'columns':[{'columnKey':'c1','header':'Source'},{'columnKey':'c2','header':'Dépendance'}],
          'rows':[{'rowKey':'r1','cells':{'c1':{'value':None,'bindingId':None,'formula':{'expr':f'=PERF_SOURCE("{period}")','sourceBindingId':'bnd-source','dialect':'trame-fr-1','state':'error','error':'#SOURCE!','signature':'v1:00000000'}},
            'c2':{'value':None,'bindingId':None,'formula':{'expr':'=A1*2','dialect':'trame-fr-1','state':'error','error':'#SOURCE!','signature':'v1:00000000'}}}}]},
       'bindings':[{'bindingId':'bnd-source','role':'series','seriesId':'fixture|SYNTHETIC|NAV','universeId':'fixture','label':'SYNTHETIC',
          'dateRule':{'kind':'report'},'observation':{'requested':'2026-08-31','observed':'2026-08-31'},'performance':{
          'version':'level-return-1','period':period,'maxAgeDays':7,
          'source':{'kind':'nav_level','currency':'UNKNOWN','distributions':'unknown','sameSeries':True},
          'start':{'requested':PERIOD_START[period],'observed':PERIOD_START[period],'value':start},
          'end':{'requested':'2026-08-31','observed':'2026-08-31','value':end}}}]}
    p['slides'][0]['elements']=[e];return p

@pytest.fixture(scope='module')
def source_engine(contrat):
    for name in ['formula-preview','formula-functions','formula-preview-graph','calculation-contract','calculation-model','table-data','period-return-preview','date-selection','period-performance','formula-source']:
        contrat.add_script_tag(url='/static/js/atelier/'+name+'.js')
    contrat.evaluate("window.TRAME_CALCULATION_CAPABILITIES={contract:'trame-calc-1',formulaSources:'trame-source-1'}")
    return contrat

@pytest.mark.parametrize('period',list(PERIOD_START))
@pytest.mark.parametrize('end',[110,95,100,0])
def test_five_periods_direct_source_and_decimal_agree(source_engine,period,end):
    p=sample(period,end=end)
    r=source_engine.evaluate('''p=>{const e=p.slides[0].elements[0],b=e.bindings[0];
      const points=[b.performance.start,b.performance.end].map(x=>({date:x.observed,value:x.value}));
      const direct=DeckMaker.periodPerformance.resolve(b,points,p.reportingDate,null);
      DeckMaker.calculationModel.recalculate(e,p.reportingDate);return {direct,p};}''',p)
    cell=r['p']['slides'][0]['elements'][0]['content']['rows'][0]['cells']
    expected=Decimal(end)/Decimal(100)-1
    assert cell['c1']['formula']['state']=='valid',cell
    assert abs(Decimal(str(cell['c1']['value']))-expected)<Decimal('1e-13')
    assert cell['c1']['value']==r['direct']['fraction']
    assert cell['c2']['value']==cell['c1']['value']*2
    assert not errors(r['p'])

@pytest.mark.parametrize('mutation', ['marker','missing','empty','wrong_type','role','orphan','duplicate','direct','future','stale','zero_start','negative_start','wrong_period','unknown_contract','unit','source_kind','currency','distributions','same_series'])
def test_association_rejections_are_symmetric(source_engine,mutation):
    p=sample();e=p['slides'][0]['elements'][0];f=e['content']['rows'][0]['cells']['c1']['formula'];b=e['bindings'][0]
    if mutation=='marker':p.pop('formulaSourceContract')
    if mutation=='missing':f['sourceBindingId']='missing'
    if mutation=='empty':f['sourceBindingId']=''
    if mutation=='wrong_type':f['sourceBindingId']=[]
    if mutation=='role':b['role']='cell'
    if mutation=='orphan':f.pop('sourceBindingId')
    if mutation=='duplicate':e['content']['rows'][0]['cells']['c2']['formula']['sourceBindingId']=b['bindingId']
    if mutation=='direct':e['content']['rows'][0]['cells']['c1']['bindingId']=b['bindingId']
    if mutation=='future':b['performance']['end']['observed']='2026-09-01'
    if mutation=='stale':b['performance']['start']['observed']='2026-07-01'
    if mutation=='zero_start':b['performance']['start']['value']=0
    if mutation=='negative_start':b['performance']['start']['value']=-1
    if mutation=='wrong_period':b['performance']['period']='3M'
    if mutation=='unknown_contract':p['formulaSourceContract']='unknown'
    if mutation=='unit':e['style']['columnStyles']['c1']={'format':{'kind':'percent','decimals':2,'currency':None}}
    if mutation=='source_kind':b['performance']['source']['kind']='aum'
    if mutation=='currency':b['performance']['source']['currency']=''
    if mutation=='distributions':b['performance']['source']['distributions']='invented'
    if mutation=='same_series':b['performance']['source']['sameSeries']=False
    js=source_engine.evaluate('p=>DeckMaker.calculationContract.errors(p)',p)
    assert errors(p) and js,(mutation,errors(p),js)

@pytest.mark.parametrize('mutation',['deleted','period','reporting','disabled','cycle','empty_period','injection'])
def test_source_errors_propagate_without_network(source_engine,mutation):
    p=sample();e=p['slides'][0]['elements'][0];cell=e['content']['rows'][0]['cells']['c1']
    if mutation=='deleted':e['bindings']=[]
    if mutation=='period':cell['formula']['expr']='=PERF_SOURCE("3M")'
    if mutation=='reporting':p['reportingDate']='2026-09-30'
    if mutation=='cycle':cell['formula']['expr']='=SI(FAUX;B1;PERF_SOURCE("1M"))'
    if mutation=='empty_period':cell['formula']['expr']='=PERF_SOURCE("")'
    if mutation=='injection':cell['formula']['expr']='=PERF_SOURCE(window.fetch("bad"))'
    r=source_engine.evaluate('''([p,disabled])=>{let calls=0;const original=window.fetch;window.fetch=()=>{calls++;throw Error('Unexpected network');};
      const cap=window.TRAME_CALCULATION_CAPABILITIES;if(disabled)window.TRAME_CALCULATION_CAPABILITIES={contract:'trame-calc-1'};
      try{DeckMaker.calculationModel.recalculate(p.slides[0].elements[0],p.reportingDate);return {p,calls};}
      finally{window.fetch=original;window.TRAME_CALCULATION_CAPABILITIES=cap;}}''',[p,mutation=='disabled'])
    cells=r['p']['slides'][0]['elements'][0]['content']['rows'][0]['cells']
    assert cells['c1']['value'] is None and cells['c2']['value'] is None
    assert cells['c1']['formula']['state']=='error' and r['calls']==0

def test_mixed_sources_and_lazy_fallback_have_local_context(source_engine):
    p=sample();e=p['slides'][0]['elements'][0];c=e['content']['rows'][0]['cells'];c['c2']=copy.deepcopy(c['c1']);c['c2']['formula']['sourceBindingId']='second'
    b=copy.deepcopy(e['bindings'][0]);b['bindingId']='second';b['seriesId']='fixture|SECOND|NAV';b['performance']['end']['value']=95;e['bindings'].append(b)
    r=source_engine.evaluate('p=>{DeckMaker.calculationModel.recalculate(p.slides[0].elements[0],p.reportingDate);return p;}',p)
    got=r['slides'][0]['elements'][0]['content']['rows'][0]['cells']
    assert abs(got['c1']['value']-.1)<1e-13 and abs(got['c2']['value']+.05)<1e-13
    assert not errors(r)

def test_literal_period_rewrite_and_source_free_fallback(source_engine):
    r=source_engine.evaluate('''()=>{const S=DeckMaker.formulaSource;
      const expr='=SI(VRAI;PERF_SOURCE("1M")*2;"PERF_SOURCE(""1M"")")';
      return {period:S.period(expr),rewritten:S.withPeriod(expr,'YTD'),fallback:DeckMaker.formulaPreview.calculate('=SIERREUR(PERF_SOURCE("1M");7)',null,{functions:true})};}''')
    assert r['period']=='1M' and r['rewritten']=='=SI(VRAI;PERF_SOURCE("YTD")*2;"PERF_SOURCE(""1M"")")'
    assert r['fallback']['value']['number']==7
