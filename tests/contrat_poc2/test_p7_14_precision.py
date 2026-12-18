"""Recette indépendante : annulation et débordements intermédiaires démontrés."""
import math,json,os
from pathlib import Path
from fractions import Fraction
from decimal import Decimal,localcontext
import pytest
from test_p7_batch10a_finance import engine,calc  # noqa: F401


CASES=[
 ('SOMME','=SOMME(A1:A3)',{'A1':1e16,'A2':1,'A3':-1e16},Fraction(1)),
 ('SOMME','=SOMME(A1:A3)',{'A1':1e308,'A2':1e308,'A3':-1e308},Fraction(1e308)),
 ('MOYENNE','=MOYENNE(A1:A2)',{'A1':1e308,'A2':1e308},Fraction(1e308)),
 ('MOYENNE','=MOYENNE(A1:A3)',{'A1':1e16,'A2':1,'A3':-1e16},Fraction(1,3)),
 ('SOMME.SI','=SOMME.SI(B1:B3;1;A1:A3)',{'A1':1e16,'A2':1,'A3':-1e16,'B1':1,'B2':1,'B3':1},Fraction(1)),
 ('SOMMEPROD','=SOMMEPROD(A1:A3;B1:B3)',{'A1':1e16,'A2':1,'A3':-1e16,'B1':1,'B2':1,'B3':1},Fraction(1)),
 ('SOMMEPROD','=SOMMEPROD(A1:A2;B1:B2)',{'A1':1e308,'A2':1e308,'B1':2,'B2':-1},Fraction(1e308)),
 ('SOMMEPROD','=SOMMEPROD(A1:A2;B1:B2)',{'A1':1e-200,'A2':1e-200,'B1':1e-124,'B2':1e-124},2*Fraction(1e-200)*Fraction(1e-124)),
 ('SOMMEPROD','=SOMMEPROD(A1:A2;B1:B2)',{'A1':1e-200,'A2':1e-200,'B1':2e-124,'B2':2e-124},2*Fraction(1e-200)*Fraction(2e-124)),
]
for start in [100.,1e300,1e-300]:
    end=math.nextafter(start,math.inf)
    CASES.append(('PERF','=PERF(A1;A2)',{'A1':end,'A2':start},Fraction(end)/Fraction(start)-1))
    with localcontext() as c:
        c.prec=100
        expected=(Decimal.from_float(end)/Decimal.from_float(start)).ln()
    CASES.append(('RENDEMENT_LOG','=RENDEMENT_LOG(A1;A2)',{'A1':end,'A2':start},expected))


def evidence(name,expr,values,expected,result):
    if not os.environ.get('TRAME_P714_AUDIT'):return
    out=Path(os.environ['TRAME_P714_AUDIT'])/'precision';out.mkdir(parents=True,exist_ok=True)
    key=name.replace('.','_')+'-'+str(next(i for i,x in enumerate(CASES) if x[1]==expr and x[2]==values))
    (out/(key+'.json')).write_text(json.dumps({'function':name,'expression':expr,'inputs':values,
        'expected_exact':str(expected),'expected_float':float(expected),'actual':result},indent=2),encoding='utf8')


@pytest.mark.parametrize('name,expr,values,expected',CASES)
def test_exact_binary_inputs_without_premature_rounding(engine,name,expr,values,expected):
    result=calc(engine,expr,values);evidence(name,expr,values,expected,result)
    assert result['ok'],result
    got=result['value']['number'];want=float(expected)
    if name=='RENDEMENT_LOG':assert abs(got-want)<=8*math.ulp(want),(got,want)
    else:assert got==want,(got,want)
