"""Protection atomique des sources associées, y compris contre un client Batch 04."""
import copy
import pytest
from fastapi.testclient import TestClient
from config import Settings
from trame_api import creer_app
from test_p6_batch04_backend import create,calculated

def sourced(p):
    p,c=calculated(p);p.update(formulaSourceContract='trame-source-1',reportingDate='2026-08-31')
    c['formula'].update(expr='=PERF_SOURCE("1M")',sourceBindingId='bnd-source');c['value']=.1
    p['slides'][0]['elements'][0]['bindings']=[{'bindingId':'bnd-source','role':'series','seriesId':'fixture|SYNTHETIC|NAV','universeId':'fixture','label':'SYNTHETIC',
       'dateRule':{'kind':'report'},'observation':{'requested':'2026-08-31','observed':'2026-08-31'},'performance':{
       'version':'level-return-1','period':'1M','maxAgeDays':7,'source':{'kind':'nav_level','currency':'UNKNOWN','distributions':'unknown','sameSeries':True},
       'start':{'requested':'2026-07-31','observed':'2026-07-31','value':100},'end':{'requested':'2026-08-31','observed':'2026-08-31','value':110}}}]
    return p,c

def put(c,pid,p,claim=True,base='current'):
    return c.put('/api/projets/'+pid,json={'projet':p,'base':p['trame']['revision'] if base=='current' else base,'auteur':'Test',
        'calculationContract':'trame-calc-1',**({'formulaSourceContract':'trame-source-1'} if claim else {})})

@pytest.mark.parametrize('enabled',[False,True])
def test_source_capability_and_persistence(tmp_path,enabled):
    with TestClient(creer_app(Settings(data_dir=tmp_path,phase6_calculations=True,phase6_formula_sources=enabled))) as c:
        pid,p=create(c);before=c.get('/api/projets/'+pid).json();p,cell=sourced(p)
        r=put(c,pid,p);assert r.status_code==(200 if enabled else 422),r.text
        saved=c.get('/api/projets/'+pid).json()
        if enabled:
            assert saved['formulaSourceContract']=='trame-source-1'
            assert saved['slides'][0]['elements'][0]['bindings'][0]['performance']['start']['value']==100
            assert put(c,pid,p).status_code==409
        else:assert saved==before

@pytest.mark.parametrize('mutation',['missing_marker','missing_binding','role','duplicate','direct','future','missing_claim','old_client_drops_all'])
def test_invalid_source_write_keeps_file_and_revision(tmp_path,mutation):
    with TestClient(creer_app(Settings(data_dir=tmp_path,phase6_calculations=True,phase6_formula_sources=True))) as c:
        pid,p=create(c);p,cell=sourced(p);r=put(c,pid,p);assert r.status_code==200,r.text
        saved=r.json();p=copy.deepcopy(saved);e=p['slides'][0]['elements'][0];cell=next(iter(e['content']['rows'][0]['cells'].values()))
        if mutation=='missing_marker':p.pop('formulaSourceContract')
        if mutation=='missing_binding':e['bindings']=[]
        if mutation=='role':e['bindings'][0]['role']='cell'
        if mutation=='duplicate':e['content']['rows'][1]['cells'][next(iter(e['content']['rows'][1]['cells']))]=copy.deepcopy(cell)
        if mutation=='direct':cell['bindingId']='bnd-source'
        if mutation=='future':e['bindings'][0]['performance']['end']['observed']='2026-09-01'
        if mutation=='old_client_drops_all':p.pop('formulaSourceContract');cell.pop('formula');e['bindings']=[]
        r=put(c,pid,p,claim=mutation not in ('missing_claim','old_client_drops_all'),base=None)
        assert r.status_code==422,r.text
        assert c.get('/api/projets/'+pid).json()==saved
