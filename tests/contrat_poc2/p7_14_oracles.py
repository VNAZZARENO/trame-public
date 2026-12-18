"""Jeux publics synthétiques et oracles Python indépendants, jamais utilisés par l'application."""
from fractions import Fraction as F
from decimal import Decimal,localcontext,ROUND_HALF_UP
import math

GRID=[[100,.01,.02,.2],[105,-.02,-.01,.3],[110,.03,.04,.5],[90,.04,.01,None],[120,.02,.03,None]]
CONFIG=[
 ('PERF','=PERF(A2;$A$1)','A1',101),('SOMME','=SOMME(A1:A5)','A1',101),
 ('MOYENNE','=MOYENNE(A1:A5)','A1',101),('MIN','=MIN(A1:A5)','A1',80),('MAX','=MAX(A1:A5)','A1',121),
 ('NB','=NB(A1:A5)','A1',None),('SI','=SI(A1>0;7;9)','A1',-1),('SIERREUR','=SIERREUR(1/A1;9)','A1',0),
 ('ARRONDI','=ARRONDI(A1/3;2)','A1',101),('ABS','=ABS(-A1)','A1',101),
 ('SOMMEPROD','=SOMMEPROD(A1:A3;D1:D3)','A1',101),('PERF_SOURCE','=PERF_SOURCE("1M")',None,None),
 ('PERF_YTD','=PERF_YTD()',None,None),('PERF_ANNUALISEE','=PERF_ANNUALISEE(A2;A1;366)','A2',106),
 ('RENDEMENT_LOG','=RENDEMENT_LOG(A2;A1)','A2',106),('VOLATILITE','=VOLATILITE(B1:B5;260)','B1',.011),
 ('SHARPE','=SHARPE(B1:B5;0,02;12)','B1',.011),('MAX_DRAWDOWN','=MAX_DRAWDOWN(A1:A5)','A4',80),
 ('CORRELATION','=CORRELATION(B1:B5;C1:C5)','B1',.011),('COVARIANCE','=COVARIANCE(B1:B5;C1:C5)','B1',.011),
 ('BETA','=BETA(B1:B5;C1:C5)','B1',.011),('VARIATION','=VARIATION(A2;A1)','A2',106),
 ('MOYENNE_PONDEREE','=MOYENNE_PONDEREE(A1:A3;D1:D3)','A1',101),
 ('PERF_CUMULEE','=PERF_CUMULEE(B1:B5)','B1',.011),('MEDIANE','=MEDIANE(A1:A5)','A2',106),
 ('ECARTYPE.STANDARD','=ECARTYPE.STANDARD(A1:A5)','A1',101),('RACINE','=RACINE(A1)','A1',121),
 ('PUISSANCE','=PUISSANCE(A1;2)','A1',101),('LN','=LN(A1)','A1',101),('EXP','=EXP(B1)','B1',.011),
 ('NB.SI','=NB.SI(A1:A5;">100")','A1',101),('SOMME.SI','=SOMME.SI(A1:A5;">100")','A1',101),
 ('RECHERCHEX','=RECHERCHEX(A2;A1:A5;C1:C5)','C2',-.011),
 ('INDEX','=INDEX(A1:C5;2;1)','A2',106),('EQUIV','=EQUIV(MAX(A1:A5);A1:A5;0)','A1',121)]
NAMES=[r[0] for r in CONFIG]
MAX_ARGS={n:128 if n in ['SOMME','MOYENNE','MIN','MAX','NB','SOMMEPROD','MEDIANE','ECARTYPE.STANDARD'] else
  0 if n=='PERF_YTD' else 1 if n in ['ABS','PERF_SOURCE','MAX_DRAWDOWN','PERF_CUMULEE','RACINE','LN','EXP'] else
  4 if n=='RECHERCHEX' else 3 if n in ['SI','PERF_ANNUALISEE','SHARPE','SOMME.SI','INDEX','EQUIV'] else 2 for n in NAMES}


def cells(grid=GRID):return {chr(65+c)+str(r+1):v for r,row in enumerate(grid) for c,v in enumerate(row)}
def changed(grid,address,value):
    rows=[r[:] for r in grid];rows[int(address[1:])-1][ord(address[0])-65]=value;return rows
def dec(x):
    x=F(x);return Decimal(x.numerator)/Decimal(x.denominator)
def moments(a,b):
    a=list(map(F,a));b=list(map(F,b));ma=sum(a)/len(a);mb=sum(b)/len(b)
    return ma,sum((x-ma)**2 for x in a)/(len(a)-1),sum((x-mb)**2 for x in b)/(len(b)-1),sum((x-ma)*(y-mb) for x,y in zip(a,b))/(len(a)-1)


def oracle(name,grid=GRID,source=(100,105)):
    a=[r[0] for r in grid];b=[r[1] for r in grid];c=[r[2] for r in grid];d=[r[3] for r in grid]
    with localcontext() as ctx:
        ctx.prec=100
        if name in ['PERF_SOURCE','PERF_YTD']:return float(F(source[1])/F(source[0])-1)
        if name=='PERF':return float(F(a[1])/F(a[0])-1)
        nums=[F(x) for x in a if x is not None]
        if name=='SOMME':return float(sum(nums))
        if name=='MOYENNE':return float(sum(nums)/len(nums))
        if name=='MIN':return min(a)
        if name=='MAX':return max(a)
        if name=='NB':return len(nums)
        if name=='SI':return 7 if a[0]>0 else 9
        if name=='SIERREUR':return 1/a[0] if a[0] else 9
        if name=='ARRONDI':return float((dec(a[0])/3).quantize(Decimal('.01'),rounding=ROUND_HALF_UP))
        if name=='ABS':return abs(a[0])
        if name in ['SOMMEPROD','MOYENNE_PONDEREE']:return float(sum(F(x)*F(y) for x,y in zip(a[:3],d[:3])))
        if name=='PERF_ANNUALISEE':return float((dec(a[1])/dec(a[0]))**(Decimal(365)/366)-1)
        if name=='RENDEMENT_LOG':return float((dec(a[1])/dec(a[0])).ln())
        if name=='VARIATION':return a[1]-a[0]
        if name=='PERF_CUMULEE':return float(math.prod(1+F(x) for x in b)-1)
        if name=='MAX_DRAWDOWN':
            peak=F(a[0]);low=F(0)
            for x in a:peak=max(peak,F(x));low=min(low,F(x)/peak-1)
            return float(low)
        if name in ['VOLATILITE','SHARPE','CORRELATION','COVARIANCE','BETA']:
            mean,va,vb,cov=moments(b,c)
            if name=='VOLATILITE':return float((dec(va)*260).sqrt())
            if name=='SHARPE':return float((dec(mean)-((1+dec(.02))**(Decimal(1)/12)-1))/dec(va).sqrt()*Decimal(12).sqrt())
            if name=='CORRELATION':return float(dec(cov)/(dec(va)*dec(vb)).sqrt())
            if name=='COVARIANCE':return float(cov)
            return float(cov/vb)
        if name=='MEDIANE':return sorted(a)[len(a)//2]
        if name=='ECARTYPE.STANDARD':return float(dec(moments(a,a)[1]).sqrt())
        if name=='RACINE':return float(dec(a[0]).sqrt())
        if name=='PUISSANCE':return float(F(a[0])**2)
        if name=='LN':return float(dec(a[0]).ln())
        if name=='EXP':return float(dec(b[0]).exp())
        if name=='NB.SI':return sum(x>100 for x in a)
        if name=='SOMME.SI':return sum(x for x in a if x>100)
        if name=='RECHERCHEX':return c[a.index(a[1])]
        if name=='INDEX':return a[1]
        if name=='EQUIV':return a.index(max(a))+1
        raise AssertionError(name)


def close(got,want):
    assert type(got) in (int,float) and math.isfinite(got)
    assert abs(got-want)<=max(64*math.ulp(want),abs(want)*1e-13),(got,want)
