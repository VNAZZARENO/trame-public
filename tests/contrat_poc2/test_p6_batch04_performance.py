"""Deux bornes et unités : dates et quotients attendus indépendants du calculateur JS."""
from decimal import Decimal
import pytest

@pytest.fixture(scope='module')
def performance(contrat):
    for name in ['table-data','period-return-preview','date-selection','period-performance']:
        contrat.add_script_tag(url='/static/js/atelier/'+name+'.js')
    return contrat

def run(page,period,points,report='2026-08-31'):
    return page.evaluate('([p,pts,rep])=>DeckMaker.periodPerformance.calculate({field:"NAV",metadata:{currency:"EUR",observationFrequency:"daily"}},p,rep,pts)',[period,points,report])

@pytest.mark.parametrize('period,requested,observed,value',[
    ('1M','2026-07-31','2026-07-31',104),('3M','2026-05-31','2026-05-29',103),
    ('6M','2026-02-28','2026-02-27',102),('YTD','2025-12-31','2025-12-31',101),('1A','2025-08-31','2025-08-29',100)])
def test_horizons_and_both_dates_with_independent_decimal(performance,period,requested,observed,value):
    points=[{'date':d,'value':v} for d,v in [('2025-08-29',100),('2025-12-31',101),('2026-02-27',102),('2026-05-29',103),('2026-07-31',104),('2026-08-31',110),('2026-09-01',99999)]]
    r=run(performance,period,points);assert r['ok'],r
    p=r['performance'];assert p['start']=={'requested':requested,'observed':observed,'value':value}
    assert p['end']=={'requested':'2026-08-31','observed':'2026-08-31','value':110}
    assert abs(Decimal(str(r['fraction']))-(Decimal(110)/Decimal(value)-1))<Decimal('1e-13')
    assert p['source']['currency']=='EUR' and p['source']['distributions']=='unknown'

@pytest.mark.parametrize('end,expected',[(110,'0.1'),(95,'-0.05'),(100,'0'),(0,'-1')])
def test_positive_negative_zero_and_zero_final_level(performance,end,expected):
    r=run(performance,'1M',[{'date':'2026-07-31','value':100},{'date':'2026-08-31','value':end}])
    assert r['ok'] and abs(Decimal(str(r['fraction']))-Decimal(expected))<Decimal('1e-13')

@pytest.mark.parametrize('points',[
    [],[{'date':'2026-08-31','value':100}],
    [{'date':'2026-07-31','value':0},{'date':'2026-08-31','value':110}],
    [{'date':'2026-07-31','value':-1},{'date':'2026-08-31','value':110}],
    [{'date':'2026-07-31','value':100},{'date':'2026-08-01','value':110}],
    [{'date':'2026-07-31','value':100},{'date':'2026-08-31','value':-1}],
])
def test_missing_stale_and_invalid_levels_cannot_be_saved(performance,points):
    r=run(performance,'1M',points);assert r.get('error') and 'performance' not in r

def test_fraction_formatter_keeps_legacy_points_unchanged(performance):
    r=performance.evaluate("()=>{const U=DeckMaker.utils;return [U.formatNumber(4.35,{kind:'percent',decimals:2,currency:null}),U.formatNumber(.0435,{kind:'percent',decimals:2,currency:null,percentBasis:'fraction'}),U.formatTextField({value:.0435,format:{kind:'percent',decimals:2,currency:null,percentBasis:'fraction'}})];}")
    assert all(v.replace('\u202f',' ').replace('\u00a0',' ')=='4,35 %' for v in r)
