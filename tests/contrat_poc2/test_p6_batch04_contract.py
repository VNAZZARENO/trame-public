"""Parité du nouveau contrat de transport JS/Python, dont les refus de JSON mal formés."""
import copy
import pytest
from trame.calculations import errors

def sample():
    return {'calculationContract':'trame-calc-1','reportingDate':'2026-08-31','slides':[{'elements':[{
        'kind':'table','content':{'rows':[{'cells':{'c1':{'value':.1,'bindingId':None,'formula':{
            'expr':'=PERF(110;100)','dialect':'trame-fr-1','state':'valid','error':None,'signature':'v1:0123abcd'}}}}]},
        'style':{'format':{'kind':'percent','percentBasis':'fraction'}},'bindings':[{
            'role':'cell','seriesId':'fixture|SYNTHETIC|NAV','dateRule':{'kind':'report'},
            'observation':{'requested':'2026-08-31','observed':'2026-08-31'},'performance':{
                'version':'level-return-1','period':'1M','maxAgeDays':7,
                'source':{'kind':'nav_level','currency':'UNKNOWN','distributions':'unknown','sameSeries':True},
                'start':{'requested':'2026-07-31','observed':'2026-07-31','value':100},
                'end':{'requested':'2026-08-31','observed':'2026-08-31','value':110}}}]}]}]}

@pytest.fixture(scope='module')
def contract(contrat):
    contrat.add_script_tag(url='/static/js/atelier/calculation-contract.js')
    return contrat

@pytest.mark.parametrize('path,value,valid',[
    ([],None,True),(['calculationContract'],'other',False),(['calculationContract'],None,False),
    (['formula','dialect'],'javascript',False),(['formula','state'],'pending',False),(['formula','signature'],'garbage',False),
    (['formula','error'],'#CYCLE!',False),(['formula','expr'],'1+1',False),(['formula','extra'],123,False),
    (['performance','period'],'1Y',False),(['performance','source','sameSeries'],False,False),
    (['performance','source','currency'],None,False),(['performance','source','kind'],'total_return_level',True),
    (['performance','start','value'],0,False),(['performance','end','value'],0,True),
    (['performance','end','observed'],'2026-09-01',False),(['performance','end','observed'],'2026-08-20',False),
    (['performance','end'],None,False),(['performance','source'],[],False),(['performance','maxAgeDays'],True,False),
    (['performance','maxAgeDays'],7.0,True),
    (['performance','start','requested'],'2026-07-30',False),
    (['reportingDate'],'2026-08-30',False),
    (['performance','period'],['1M'],False),
])
def test_contract_acceptance_and_rejection_match(contract,path,value,valid):
    p=sample();element=p['slides'][0]['elements'][0]
    if path:
        if path[0]=='formula':target=element['content']['rows'][0]['cells']['c1'];keys=path
        elif path[0]=='performance':target=element['bindings'][0];keys=path
        else:target=p;keys=path
        for k in keys[:-1]:target=target[k]
        target[keys[-1]]=value
    py=errors(copy.deepcopy(p));js=contract.evaluate('p=>DeckMaker.calculationContract.errors(p)',p)
    assert (not py)==valid,py
    assert (not js)==valid,js

@pytest.mark.parametrize('value,basis,valid',[(.1,'fraction',True),(10,'fraction',False),(.1,None,False),(None,'fraction',False),(False,'fraction',False)])
def test_bound_fraction_and_format_are_checked_together(contract,value,basis,valid):
    p=sample();e=p['slides'][0]['elements'][0];e['bindings'][0]['bindingId']='synthetic-bound'
    e['content']['rows'][0]['rowKey']='r1';e['content']['rows'][0]['cells']['p']={'value':value,'bindingId':'synthetic-bound'}
    fmt={'kind':'percent','decimals':2,'currency':None}
    if basis is not None:fmt['percentBasis']=basis
    e['style']['columnStyles']={'p':{'format':fmt}}
    assert (not errors(p))==valid
    assert (not contract.evaluate('p=>DeckMaker.calculationContract.errors(p)',p))==valid
