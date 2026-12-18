"""Targeted save/API guarantees; synthetic files only, existing internal-auth contract."""
import copy
import errno

import pytest
from tests.test_trame import client, reglages  # noqa: F401
from trame import fichiers, projets


def create(client):
    r=client.post('/api/projets',json={'nom':'Revision API synthetique','auteur':'Test'})
    assert r.status_code==200
    url='/api/projets/'+r.json()['projectId']
    return url,client.get(url).json()


def test_valid_revision_then_stale_does_not_overwrite(client):
    url,before=create(client)
    current=copy.deepcopy(before);current['name']='Revision valide'
    r=client.put(url,json={'projet':current,'auteur':'Test','base':before['trame']['revision']})
    assert r.status_code==200
    after=r.json()
    assert after['trame']['revision']==before['trame']['revision']+1
    r=client.put(url,json={'projet':before,'auteur':'Ancienne session','base':before['trame']['revision']})
    assert r.status_code==409
    assert client.get(url).json()==after


@pytest.mark.parametrize('base',['0',False,0.5,[],{},-1])
def test_malformed_revision_rejected_without_write(client,base):
    url,before=create(client)
    p=copy.deepcopy(before);p['name']='Ne doit pas ecraser'
    r=client.put(url,json={'projet':p,'auteur':'Test','base':base})
    assert r.status_code==422,(base,r.status_code)
    assert client.get(url).json()==before


@pytest.mark.parametrize('explicit_null',[False,True])
def test_missing_revision_is_documented_legacy_unprotected_mode(client,explicit_null):
    url,before=create(client)
    first=copy.deepcopy(before);first['name']='Premiere sauvegarde'
    assert client.put(url,json={'projet':first,'base':0}).status_code==200
    # Historical contract: omission/null explicitly lacks the concurrency guarantee.
    payload={'projet':before,'auteur':'Mode historique sans revision'}
    if explicit_null:payload['base']=None
    r=client.put(url,json=payload)
    assert r.status_code==200
    assert r.json()['name']==before['name']
    assert r.json()['trame']['revision']==2


def test_integer_json_number_revision_is_checked(client):
    url,p=create(client)
    r=client.put(url,json={'projet':p,'base':0.0})
    assert r.status_code==200
    assert client.put(url,json={'projet':p,'base':0.0}).status_code==409
    assert client.get(url).json()==r.json()


def test_invalid_project_and_unknown_identifier_are_not_written(client):
    url,before=create(client)
    invalid=copy.deepcopy(before);invalid['projectId']='prj-autre'
    assert client.put(url,json={'projet':invalid,'base':0}).status_code==422
    assert client.get(url).json()==before
    for suffix in ('prj-inconnu','prj-inconnu%0A','..%2F..%2Fconfig'):
        assert client.get('/api/projets/'+suffix).status_code==404


def test_occupied_file_503_preserves_previous_project(client,monkeypatch):
    url,before=create(client)
    def occupied(*args):raise fichiers.FichierOccupe(errno.EACCES,'Fichier synthetique occupe')
    monkeypatch.setattr(projets,'_ecrire',occupied)
    r=client.put(url,json={'projet':before,'base':0})
    assert r.status_code==503
    assert r.headers['Retry-After']=='2'
    assert client.get(url).json()==before


def test_direct_internal_api_has_no_application_authentication(client):
    url,p=create(client)
    # This describes the local backend only; it does not validate gateway/network access controls.
    assert client.get(url).status_code==200
    p['name']='Auteur declaratif non authentifie'
    assert client.put(url,json={'projet':p,'base':0,'auteur':'Nom libre'}).status_code==200
    catalog=client.get('/api/themes')
    assert catalog.status_code==200
    assert client.put('/api/themes',json={'catalog':catalog.json(),'base':catalog.json()['revision']}).status_code==200
    assert client.delete(url).status_code==200
