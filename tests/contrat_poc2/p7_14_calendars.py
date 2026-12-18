"""Illustrations d'appariement, pas une nouvelle convention de production."""
from p7_14_oracles import moments,dec
from decimal import localcontext

CASES=[
 {'id':'aligned','ad':['01','02','03','04'],'a':[.01,.04,-.02,.03],'bd':['01','02','03','04'],'b':[.02,-.01,.05,.01]},
 {'id':'shifted','ad':['01','02','03','04'],'a':[.01,.04,-.02,.03],'bd':['02','03','04','05'],'b':[.02,-.01,.05,.01]},
 {'id':'missing_inner','ad':['01','02','03','04','05'],'a':[.01,.02,-.03,.04,.05],'bd':['01','02','04','05','06'],'b':[.01,-.02,.04,.03,-.01]},
 {'id':'duplicates','ad':['01','02','02','03'],'a':[.01,.04,-.02,.03],'bd':['01','02','03','04'],'b':[.02,-.01,.05,.01]},
 {'id':'unequal','ad':['01','02','03','04'],'a':[.01,.04,-.02,.03],'bd':['02','03','04'],'b':[.02,-.01,.05]},
 {'id':'daily_weekly','ad':['01','02','03','04'],'a':[.01,.04,-.02,.03],'bd':['01','08','15','22'],'b':[.02,-.01,.05,.01]},
 {'id':'reversed','ad':['01','02','03','04'],'a':[.01,.04,-.02,.03],'bd':['04','03','02','01'],'b':[.02,-.01,.05,.01]},
]
for c in CASES:
    for k in ['ad','bd']:c[k]=['2026-01-'+x for x in c[k]]


def statistic(name,a,b):
    _,va,vb,cov=moments(a,b)
    with localcontext() as ctx:
        ctx.prec=100
        return float(cov) if name=='COVARIANCE' else float(cov/vb) if name=='BETA' else float(dec(cov)/(dec(va)*dec(vb)).sqrt())


def joined(c):
    if len(set(c['ad']))!=len(c['ad']) or len(set(c['bd']))!=len(c['bd']):return None,'DUPLICATE_DATE_RULE_UNAPPROVED'
    a=dict(zip(c['ad'],c['a']));b=dict(zip(c['bd'],c['b']));common=sorted(set(a)&set(b))
    if len(common)<2:return None,'INSUFFICIENT_COMMON_DATES'
    return ([a[d] for d in common],[b[d] for d in common]),None
