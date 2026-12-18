"""Refus atomiques du nouveau transport, capacités désactivées et conflit de révision."""
import copy
import json
from pathlib import Path
from fastapi.testclient import TestClient
import pytest
from config import Settings
from trame_api import creer_app

def create(client):
    pid=client.post('/api/projets',json={'nom':'Contrat calcul SYNTHETIQUE','auteur':'Test'}).json()['projectId']
    p=client.get('/api/projets/'+pid).json()
    fixture=json.loads((Path(__file__).parent/'contrat_poc2/fixtures/poc2_complet.json').read_text(encoding='utf-8'))
    table=copy.deepcopy(next(e for e in fixture['slides'][0]['elements'] if e['kind']=='table'))
    table['bindings']=[]
    for row in table['content']['rows']:
        for cell in row['cells'].values():cell['bindingId']=None
    p['slides'][0]['elements']=[table]
    return pid,p

def calculated(p):
    p=copy.deepcopy(p);p['calculationContract']='trame-calc-1'
    cell=next(iter(p['slides'][0]['elements'][0]['content']['rows'][0]['cells'].values()))
    cell.update(value=.05,bindingId=None,formula={'expr':'=PERF(105;100)','dialect':'trame-fr-1','state':'valid','error':None,'signature':'v1:0123abcd'})
    return p,cell

def put(client,pid,p,base):return client.put('/api/projets/'+pid,json={'projet':p,'base':base,'auteur':'Test','calculationContract':'trame-calc-1'})

def test_disabled_server_refuses_new_contract_without_modifying_file(tmp_path):
    # Phase 8 D1 : le moteur est actif par défaut ; ce refus atomique vaut pour la coupure d'urgence explicite.
    with TestClient(creer_app(Settings(data_dir=tmp_path,phase6_calculations=False))) as c:
        pid,p=create(c);before=c.get('/api/projets/'+pid).json();new,_=calculated(p)
        r=put(c,pid,new,p['trame']['revision']);assert r.status_code==422,r.text
        assert c.get('/api/projets/'+pid).json()==before

@pytest.mark.parametrize('env,enabled',[(None,True),('1',True),('true',True),(' YES ',True),('On',True),('oui',True),('',True),('  ',True),
                                        ('0',False),('false',False),(' No',False),('non',False),('OFF ',False),('Disabled',False)])
def test_d1_default_enabled_and_explicit_emergency_switch(tmp_path,monkeypatch,env,enabled):
    """Phase 8 D1 : sans réglage, calculs et sources de formules actifs (page Workspace et sauvegarde) ; seule une valeur
    explicite les coupe, chacun séparément."""
    for name in ('TRAME_PHASE6_CALCULATIONS','TRAME_PHASE6_FORMULA_SOURCES'):
        if env is None:monkeypatch.delenv(name,raising=False)
        else:monkeypatch.setenv(name,env)
    s=Settings(data_dir=tmp_path);assert s.phase6_calculations is enabled and s.phase6_formula_sources is enabled
    with TestClient(creer_app(s)) as c:
        pid,p=create(c);new,_=calculated(p)
        page=c.get('/projets/'+pid).text
        assert ('"contract": "trame-calc-1"' in page) is enabled and ('"formulaSources": "trame-source-1"' in page) is enabled
        r=put(c,pid,new,p['trame']['revision']);assert r.status_code==(200 if enabled else 422),r.text
    monkeypatch.setenv('TRAME_PHASE6_CALCULATIONS','1');monkeypatch.setenv('TRAME_PHASE6_FORMULA_SOURCES','0')
    s=Settings(data_dir=tmp_path);assert s.phase6_calculations and not s.phase6_formula_sources

@pytest.mark.parametrize('name',['TRAME_PHASE6_CALCULATIONS','TRAME_PHASE6_FORMULA_SOURCES'])
@pytest.mark.parametrize('env',['2','vrai','enable','1 0','actif','-'])
def test_d1_invalid_value_is_an_explicit_configuration_error(tmp_path,monkeypatch,name,env):
    """Clôture P8 : une valeur inconnue n'active jamais silencieusement le moteur ; erreur explicite nommant la variable."""
    monkeypatch.delenv('TRAME_PHASE6_CALCULATIONS',raising=False);monkeypatch.delenv('TRAME_PHASE6_FORMULA_SOURCES',raising=False)
    monkeypatch.setenv(name,env)
    with pytest.raises(ValueError,match=name+r".*Valeurs admises"):Settings(data_dir=tmp_path)

def test_enabled_server_persists_and_conflict_preserves_revision(tmp_path):
    with TestClient(creer_app(Settings(data_dir=tmp_path,phase6_calculations=True))) as c:
        pid,p=create(c);new,_=calculated(p);base=p['trame']['revision']
        r=put(c,pid,new,base);assert r.status_code==200,r.text
        saved=r.json();assert saved['calculationContract']=='trame-calc-1'
        assert put(c,pid,new,base).status_code==409
        assert c.get('/api/projets/'+pid).json()==saved

def test_unaware_client_cannot_drop_calculations_even_without_revision(tmp_path):
    with TestClient(creer_app(Settings(data_dir=tmp_path,phase6_calculations=True))) as c:
        pid,p=create(c);new,_=calculated(p);r=put(c,pid,new,p['trame']['revision']);assert r.status_code==200,r.text
        saved=r.json();legacy=copy.deepcopy(saved);legacy.pop('calculationContract')
        for e in legacy['slides'][0]['elements']:
            for row in e['content']['rows']:
                for cell in row['cells'].values():cell.pop('formula',None)
        refusal=c.put('/api/projets/'+pid,json={'projet':legacy,'base':None,'auteur':'Ancien client'})
        assert refusal.status_code==422 and 'capacité' in refusal.text
        assert c.get('/api/projets/'+pid).json()==saved

@pytest.mark.parametrize('mutation',['dialect','pending','signature','linked','unknown','error_with_value'])
def test_invalid_formula_is_rejected_atomically(tmp_path,mutation):
    with TestClient(creer_app(Settings(data_dir=tmp_path,phase6_calculations=True))) as c:
        pid,p=create(c);before=c.get('/api/projets/'+pid).json();new,cell=calculated(p)
        if mutation=='dialect':cell['formula']['dialect']='js'
        if mutation=='pending':cell['formula']['state']='pending'
        if mutation=='signature':cell['formula']['signature']=1
        if mutation=='linked':cell['bindingId']='not-a-binding'
        if mutation=='unknown':cell['formula']['executable']='unsafe'
        if mutation=='error_with_value':cell['formula'].update(state='error',error='#CYCLE!')
        r=put(c,pid,new,p['trame']['revision']);assert r.status_code==422,r.text
        assert c.get('/api/projets/'+pid).json()==before

@pytest.mark.parametrize('mutation',[None,'fraction','unit','period','future','end_rule'])
def test_two_bounds_fraction_and_calendar_are_validated_on_real_api(tmp_path,mutation):
    with TestClient(creer_app(Settings(data_dir=tmp_path,phase6_calculations=True))) as c:
        pid,p=create(c);before=c.get('/api/projets/'+pid).json();p['calculationContract']='trame-calc-1';p['reportingDate']='2026-08-31'
        table=p['slides'][0]['elements'][0];row=table['content']['rows'][0];key=table['content']['columns'][0]['columnKey'];cell=row['cells'][key]
        cell.update(value=.1,bindingId='bnd-synthetic')
        desc={'version':'level-return-1','period':'1M','maxAgeDays':7,'source':{'kind':'nav_level','currency':'EUR','distributions':'unknown','sameSeries':True},
              'start':{'requested':'2026-07-31','observed':'2026-07-31','value':100},'end':{'requested':'2026-08-31','observed':'2026-08-31','value':110}}
        binding={'bindingId':'bnd-synthetic','role':'cell','seriesId':'fixture|SYNTHETIC|NAV','universeId':'fixture','label':'SYNTHETIC',
                 'dateRule':{'kind':'report'},'observation':{'requested':'2026-08-31','observed':'2026-08-31'},'performance':desc}
        table['bindings']=[binding]
        fmt={'kind':'percent','decimals':2,'currency':None,'percentBasis':'fraction'}
        table['style'].setdefault('cellStyles',{}).setdefault(row['rowKey'],{})[key]={'format':fmt}
        if mutation=='fraction':cell['value']=10
        if mutation=='unit':fmt.pop('percentBasis')
        if mutation=='period':desc['start'].update(requested='2026-07-30',observed='2026-07-30')
        if mutation=='future':desc['end']['observed']='2026-09-01'
        if mutation=='end_rule':binding['dateRule']={'kind':'fixed','date':'2026-07-31'}
        r=put(c,pid,p,p['trame']['revision'])
        assert r.status_code==(200 if mutation is None else 422),r.text
        if mutation is not None:assert c.get('/api/projets/'+pid).json()==before
