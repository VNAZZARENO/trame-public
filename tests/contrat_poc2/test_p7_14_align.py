"""P7-14 A-ALIGN (décisions D1–D5) : BETA/CORRELATION/COVARIANCE à 4 arguments par date.
Oracle : p7_14_calendars (intersection exacte, Fraction/Decimal), indépendant du moteur."""
import json,os
from pathlib import Path
import pytest
from test_p7_batch10a_finance import engine  # noqa: F401
from p7_14_oracles import close
from p7_14_calendars import CASES,statistic,joined

NAMES=['BETA','CORRELATION','COVARIANCE']
CALC="""([e,v])=>{const notes=[];const r=DeckMaker.formulaPreview.calculate(e,x=>v[x.address],{functions:true,notice:t=>notes.push(t)});return {r,notes}}"""


def calc(engine,expr,values):
    out=engine.evaluate(CALC,[expr,values])
    if os.environ.get('TRAME_P714_AUDIT'):
        d=Path(os.environ['TRAME_P714_AUDIT'])/'align';d.mkdir(parents=True,exist_ok=True)
        with open(d/'calculs.jsonl','a',encoding='utf8') as f:f.write(json.dumps({'expr':expr,'inputs':values,'out':out},ensure_ascii=False)+'\n')
    return out['r'],out['notes']


def grid(a,b,ad,bd):
    v={'A'+str(i+1):x for i,x in enumerate(a)}|{'B'+str(i+1):x for i,x in enumerate(b)}
    v|={'C'+str(i+1):x for i,x in enumerate(ad)}|{'D'+str(i+1):x for i,x in enumerate(bd)};return v


def four(name,na,nb):return '='+name+'(A1:A%d;B1:B%d;C1:C%d;D1:D%d)'%(na,nb,na,nb)


@pytest.mark.parametrize('name',NAMES)
@pytest.mark.parametrize('case',CASES,ids=[c['id'] for c in CASES])
def test_four_arguments_exact_date_intersection(engine,name,case):
    r,notes=calc(engine,four(name,len(case['a']),len(case['b'])),grid(case['a'],case['b'],case['ad'],case['bd']))
    common,blocked=joined(case)
    if blocked=='DUPLICATE_DATE_RULE_UNAPPROVED':assert not r['ok'] and r['error']['kind']=='TYPE' and 'dupliqu' in r['error']['message'],r
    elif blocked=='INSUFFICIENT_COMMON_DATES':assert not r['ok'] and r['error']['kind']=='DIVISION',r
    else:
        assert r['ok'],r;close(r['value']['number'],statistic(name,*common))
        assert notes==['Échantillon faible : %d observations communes'%len(common[0])],notes


@pytest.mark.parametrize('bad',['2026-02-30','2026-2-03','09/11/2026','2026-11-09T00:00:00Z',46000,True,' 2026-11-09'])
def test_invalid_or_ambiguous_dates_refused(engine,bad):
    a=[.01,.02,.03];b=[.03,.01,.02];ad=['2026-01-02','2026-01-05',bad];bd=['2026-01-02','2026-01-05','2026-01-06']
    r,_=calc(engine,four('BETA',3,3),grid(a,b,ad,bd))
    assert not r['ok'] and r['error']['kind']=='TYPE' and 'date' in r['error']['message'].lower(),r


def test_date_range_shape_empty_date_and_arity(engine):
    v=grid([.01,.02,.03],[.03,.01,.02],['2024-02-29','2024-03-01','2024-03-04'],['2024-02-29','2024-03-01','2024-03-04'])
    r,_=calc(engine,'=COVARIANCE(A1:A3;B1:B3;C1:C2;D1:D3)',v);assert not r['ok'] and r['error']['kind']=='TYPE',r
    r,_=calc(engine,'=COVARIANCE(A1:A3;B1:B3;C1:C3)',v);assert not r['ok'] and r['error']['kind']=='TYPE',r
    r,_=calc(engine,four('COVARIANCE',3,3),v|{'C2':None});assert not r['ok'] and r['error']['kind']=='EMPTY',r
    r,_=calc(engine,four('COVARIANCE',3,3),v|{'A2':None});assert not r['ok'] and r['error']['kind']=='EMPTY','valeur manquante jamais filtrée'
    r,_=calc(engine,four('COVARIANCE',3,3),v);assert r['ok'],r  # 29/02/2024 valide (bissextile)


@pytest.mark.parametrize('n',[0,1,2,29,30])
def test_minimum_and_small_sample_notice(engine,n):
    days=['2026-%02d-%02d'%(1+i//28,1+i%28) for i in range(40)]
    a=[((i*7)%11-5)/100 for i in range(40)];b=[((i*5)%13-6)/100 for i in range(40)]
    bd=days[:n]+['2027-%02d-%02d'%(1+i//28,1+i%28) for i in range(40-n)]  # n dates communes exactement
    r,notes=calc(engine,four('BETA',40,40),grid(a,b,days,bd))
    if n<2:assert not r['ok'] and r['error']['kind']=='DIVISION' and str(n) in r['error']['message'],r;return
    assert r['ok'],r;close(r['value']['number'],statistic('BETA',a[:n],b[:n]))
    assert notes==([] if n>=30 else ['Échantillon faible : %d observations communes'%n]),notes


def test_zero_variance_rules(engine):
    d=['2026-01-02','2026-01-05','2026-01-06']
    r,_=calc(engine,four('COVARIANCE',3,3),grid([.01,.01,.01],[.03,.01,.02],d,d));assert r['ok'] and r['value']['number']==0,r
    r,_=calc(engine,four('BETA',3,3),grid([.01,.02,.03],[.02,.02,.02],d,d));assert r['error']['kind']=='DIVISION',r
    r,_=calc(engine,four('CORRELATION',3,3),grid([.01,.01,.01],[.03,.01,.02],d,d));assert r['error']['kind']=='DIVISION',r


@pytest.mark.parametrize('name',NAMES)
def test_two_arguments_unchanged_with_position_notice(engine,name):
    c=CASES[1];v=grid(c['a'],c['b'],[],[])
    r,notes=calc(engine,'='+name+'(A1:A4;B1:B4)',v)
    assert r['ok'];close(r['value']['number'],statistic(name,c['a'],c['b']))
    assert notes==['Appariement par position : correspondance des dates non vérifiée.'],notes

# Clôture P7-14 : un vide sur une date NON commune est ignoré ; sur une date commune → #DONNEE! ;
# les dates (invalides, dupliquées) sont contrôlées AVANT les valeurs, même hors intersection.
D4=['2026-01-01','2026-01-02','2026-01-05','2026-01-06']


@pytest.mark.parametrize('name',NAMES)
def test_missing_value_outside_intersection_ignored(engine,name):
    a=[None,.03,.01,.02];b=[.01,.05,.01]  # exemple de la mission : fonds vide au 01/01, indice sans 01/01
    r,notes=calc(engine,four(name,4,3),grid(a,b,D4,D4[1:]))
    assert r['ok'],r;close(r['value']['number'],statistic(name,a[1:],b))
    assert notes==['Échantillon faible : 3 observations communes'],notes
    r,_=calc(engine,four(name,3,4),grid(b,a,D4[1:],D4));assert r['ok'],r  # vide côté 2e série, hors intersection
    close(r['value']['number'],statistic(name,b,a[1:]))


@pytest.mark.parametrize('side',['A','B'])
def test_missing_value_on_common_date_refused(engine,side):
    v=grid([.04,.03,.01,.02],[.01,.05,.01],D4,D4[1:])|{side+'2':None}
    for name in NAMES:
        r,_=calc(engine,four(name,4,3),v);assert not r['ok'] and r['error']['kind']=='EMPTY',(name,r)


@pytest.mark.parametrize('bad',['2026-02-30','2026-01-01'])  # invalide, puis doublon, sur une ligne hors intersection et vide
def test_invalid_or_duplicate_date_outside_intersection_refused(engine,bad):
    a=[.04,.03,.01,None];b=[.01,.05,.01];ad=D4[:3]+[bad]
    r,_=calc(engine,four('BETA',4,3),grid(a,b,ad,D4[1:]))
    assert not r['ok'] and r['error']['kind']=='TYPE' and 'date' in r['error']['message'].lower(),r


def test_two_arguments_missing_value_still_refused(engine):
    r,_=calc(engine,'=BETA(A1:A3;B1:B3)',grid([None,.03,.01],[.01,.05,.01],[],[]))
    assert not r['ok'] and r['error']['kind']=='EMPTY',r
