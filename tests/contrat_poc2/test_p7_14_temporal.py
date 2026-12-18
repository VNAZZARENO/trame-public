import calendar,datetime as dt,json,os,copy
from pathlib import Path
import pytest
from test_p7_batch10a_finance import engine  # noqa: F401
from test_p6_batch05_source import sample
from p7_14_oracles import close,oracle
from p7_14_calendars import CASES,statistic,joined


def record(folder,name,value):
    if not os.environ.get('TRAME_P714_AUDIT'):return
    out=Path(os.environ['TRAME_P714_AUDIT'])/folder;out.mkdir(parents=True,exist_ok=True)
    (out/(name+'.json')).write_text(json.dumps(value,indent=2),encoding='utf8')


@pytest.mark.parametrize('name',['BETA','CORRELATION','COVARIANCE'])
@pytest.mark.parametrize('case',CASES,ids=[c['id'] for c in CASES])
def test_positional_math_and_quantified_date_alignment_gap(engine,name,case):
    values={'A'+str(i+1):x for i,x in enumerate(case['a'])}|{'B'+str(i+1):x for i,x in enumerate(case['b'])}
    expr='='+name+'(A1:A'+str(len(case['a']))+';B1:B'+str(len(case['b']))+')'
    result=engine.evaluate('([e,v])=>DeckMaker.formulaPreview.calculate(e,r=>v[r.address],{functions:true})',[expr,values])
    common,blocked=joined(case);date_result=statistic(name,*common) if common else None
    if len(case['a'])!=len(case['b']):assert not result['ok'] and result['error']['kind']=='TYPE';position_result=None
    else:
        position_result=statistic(name,case['a'],case['b']);assert result['ok'];close(result['value']['number'],position_result)
    if case['id']=='aligned':assert date_result==position_result
    if case['id']=='shifted':assert abs(date_result-position_result)>1e-5
    record('alignment',name+'-'+case['id'],{'case':case,'expression':expr,'actual':result,'positional_oracle':position_result,
        'illustrative_unique_date_intersection_oracle':date_result,'delta':date_result-position_result if date_result is not None and position_result is not None else None,
        'join_block':blocked,'spec_status':'BLOCKED_BUSINESS_ARBITRATION_REQUIRED','date_intersection_not_approved_for_production':True})


def start_date(end,period):
    if period=='YTD':return dt.date(end.year-1,12,31)
    n={'1M':1,'3M':3,'6M':6,'1A':12}[period];m=end.year*12+end.month-1-n;y,m=divmod(m,12);m+=1
    last=calendar.monthrange(y,m)[1];day=last if end.day==calendar.monthrange(end.year,end.month)[1] else min(end.day,last)
    return dt.date(y,m,day)


@pytest.mark.parametrize('period',['1M','3M','6M','YTD','1A'])
@pytest.mark.parametrize('end',[dt.date(2024,2,29),dt.date(2025,3,31),dt.date(2026,1,1)])
def test_source_horizons_leap_year_end_of_month_observed_before_requested(engine,period,end):
    p=sample(period,start=100,end=105);p['reportingDate']=str(end);b=p['slides'][0]['elements'][0]['bindings'][0]
    start=start_date(end,period)
    b['performance']['source']['currency']='EUR'
    b['performance']['start']={'requested':str(start),'observed':str(start-dt.timedelta(days=1)),'value':100}
    b['performance']['end']={'requested':str(end),'observed':str(end-dt.timedelta(days=1)),'value':105}
    b['observation']={'requested':str(end),'observed':str(end-dt.timedelta(days=1))}
    before=copy.deepcopy(p)
    actual=engine.evaluate('p=>{DeckMaker.calculationModel.recalculate(p.slides[0].elements[0],p.reportingDate);return p}',p)
    a=actual['slides'][0]['elements'][0]
    if end-dt.timedelta(days=1)<=start:
        # Fin observée le jour du début demandé (YTD au 01/01) : ce point est aussi le meilleur début
        # disponible, le snapshot (début plus ancien) est donc contradictoire → refus explicite, jamais 0.
        c=a['content']['rows'][0]['cells']['c1'];assert c['value'] is None and c['formula']['error']=='#SOURCE!',c
        record('temporal',period+'-'+str(end),{'input':before,'actual':actual,'expected':'#SOURCE!'});return
    assert a['content']['rows'][0]['cells']['c1']['formula']['state']=='valid'
    close(a['content']['rows'][0]['cells']['c1']['value'],oracle('PERF_SOURCE'))
    assert a['bindings']==before['slides'][0]['elements'][0]['bindings']
    record('temporal',period+'-'+str(end),{'input':before,'actual':actual,'expected_fraction':.05})


@pytest.mark.parametrize('fault',['future_start','future_end','stale','zero_start','missing_history'])   # P10-26 : 'negative_end' retiré (arbitrage 19/11 : seul le dénominateur nul est refusé, plus de qualification de série)
def test_bad_source_snapshot_is_explicit_error_never_zero(engine,fault):
    p=sample();b=p['slides'][0]['elements'][0]['bindings'][0]
    if fault=='future_start':b['performance']['start']['observed']='2026-08-01'
    if fault=='future_end':b['performance']['end']['observed']='2026-09-01'
    if fault=='stale':b['performance']['end']['observed']='2026-08-01'
    if fault=='zero_start':b['performance']['start']['value']=0
    if fault=='missing_history':b['performance']['start']['observed']='2026-08-15'
    if fault=='negative_end':b['performance']['end']['value']=-1
    actual=engine.evaluate('p=>{DeckMaker.calculationModel.recalculate(p.slides[0].elements[0],p.reportingDate);return p}',p)
    c=actual['slides'][0]['elements'][0]['content']['rows'][0]['cells']['c1']
    assert c['value'] is None and c['formula']['error']=='#SOURCE!'
