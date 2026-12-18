"""P7-E7 : formats, source unique, provenance et ancrages ; données synthétiques uniquement."""
import copy,io,json,os,zipfile
from pathlib import Path
import pytest
from trame import commentaires,commentaires_pptx,conversion,export_service,projets
from conftest import fixture_projet,sans_genres
from e7_fixture import fixture

@pytest.mark.parametrize('kind',['modern','classic'])
def test_import_populates_single_store(reglages,tmp_path,kind):
    path=fixture(tmp_path/(kind+'.pptx'),kind)
    project,report=conversion.convertir(reglages,path,None,path.name)
    entries=report.get('_commentaires',[])
    assert len(entries)==2
    assert entries[1]['parentId']==entries[0]['id']
    assert all(c['authorName']=='Auteur synthétique' and c['origin']['format']==kind for c in entries)
    assert entries[0]['target']['slideId']==project['slides'][0]['slideId']
    if kind=='modern':assert entries[0]['target']['elementId'] in {e['elementId'] for e in project['slides'][0]['elements']}

def test_export_uses_comment_store(reglages,enregistrer):
    p=enregistrer(sans_genres(fixture_projet(),'image','chart','table'))
    commentaires.modifier(reglages,p['projectId'],{'base':0,'action':'create','target':{'slideId':p['slides'][0]['slideId'],'elementId':None},'authorName':'Auteur synthétique','text':'Commentaire exporté'})
    plan,data,_=export_service.preparer(reglages,p);assert data and not plan.bloquant
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert any(n.startswith('ppt/comments/') for n in z.namelist())

def imported(reglages,tmp_path,kind='modern'):
    path=fixture(tmp_path/(kind+'.pptx'),kind);p,b=conversion.convertir(reglages,path,None,path.name)
    return commentaires.creer_import(reglages,p,'Test synthétique',b.pop('_commentaires'))

def proof(name,value):
    out=os.environ.get('TRAME_E7_AUDIT_DIR')
    if out:
        p=Path(out)/'backend';p.mkdir(parents=True,exist_ok=True)
        if isinstance(value,bytes):(p/name).write_bytes(value)
        else:(p/name).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')

@pytest.mark.parametrize('source',['modern','classic'])
@pytest.mark.parametrize('output',['modern','classic'])
def test_roundtrip_author_threads_source_only_and_no_duplicates(reglages,tmp_path,source,output):
    p=imported(reglages,tmp_path,source);state=commentaires.lire(reglages,p['projectId']);assert len(state['entries'])==2
    assert 'synthetic@example.invalid' not in json.dumps(state) and 'providerId' not in json.dumps(state) and 'userId' not in json.dumps(state)
    original=copy.deepcopy(p)
    for turn in (1,2):
        plan,raw,ctx=export_service.preparer(reglages,p,output);assert raw and not plan.bloquant
        assert projets.lire(reglages,p['projectId'])==original
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            parts=[n for n in z.namelist() if n.startswith('ppt/comments/') and n.endswith('.xml')]
            assert len(parts)==1
            assert (output=='modern')==('modern' in parts[0])
        path=tmp_path/f'round-{turn}.pptx';path.write_bytes(raw)
        nextp,b=conversion.convertir(reglages,path,None,path.name);entries=b.pop('_commentaires')
        assert len(entries)==2 and [c['text'] for c in entries]==[c['text'] for c in state['entries']]
        assert [c['authorName'] for c in entries]==[c['authorName'] for c in state['entries']]
        assert entries[1]['parentId']==entries[0]['id']
        if output=='classic':assert entries[0]['target']['elementId'] is None
        if output=='modern' and source=='modern':assert entries[0]['target']['elementId'] is not None
        proof(f'{source}-{output}-{turn}.pptx',raw);proof(f'{source}-{output}-{turn}-project.json',p);proof(f'{source}-{output}-{turn}-comments.json',state)
        p=commentaires.creer_import(reglages,nextp,'Test synthétique',entries);original=copy.deepcopy(p);state=commentaires.lire(reglages,p['projectId'])

def test_history_persistence_revision_and_no_project_mutation(reglages,tmp_path,client):
    p=imported(reglages,tmp_path);pid=p['projectId'];url=f'/api/projets/{pid}/commentaires';before=client.get(url).json();cid=before['entries'][0]['id']
    r=client.put(url,json={'base':before['revision'],'action':'edit','commentId':cid,'authorName':'Éditeur synthétique','text':'<script>alert(1)</script>'});assert r.status_code==200
    after=r.json();assert after['entries'][0]['authorName']==before['entries'][0]['authorName'] and after['entries'][0]['origin']==before['entries'][0]['origin']
    assert client.put(url,json={'base':before['revision'],'action':'delete','commentId':cid}).status_code==409
    undo=client.put(url,json={'base':after['revision'],'action':'undo'}).json();assert undo['entries']==before['entries'] and undo['canRedo']
    redo=client.put(url,json={'base':undo['revision'],'action':'redo'}).json();assert redo['entries']==after['entries']
    assert commentaires.lire(reglages,pid)==redo and projets.lire(reglages,pid)==p
    assert '_history' not in redo

def orphan(reglages,tmp_path):
    p=imported(reglages,tmp_path);pid=p['projectId'];old=p['slides'][0]['slideId'];draft=copy.deepcopy(p)
    draft['slides']=[{'slideId':'sld-e7-active','name':'Diapositive active synthétique','background':'#FFFFFF','elements':[]}];draft.pop('sections',None)
    saved=projets.enregistrer(reglages,pid,draft,'Test synthétique',p['trame']['revision'])
    return saved,commentaires.lire(reglages,pid),old

@pytest.mark.parametrize('decision',['reassign','trameOnly','delete'])
def test_orphan_explicit_atomic_resolution_undo_redo_and_export(reglages,tmp_path,client,decision):
    p,state,old=orphan(reglages,tmp_path);pid=p['projectId'];root=state['entries'][0];url=f'/api/projets/{pid}/commentaires'
    report=client.post(f'/api/projets/{pid}/export/rapport',json={'revision':p['trame']['revision']});assert report.status_code==200
    assert not report.json()['exportable'] and report.json()['commentaires']['orphelins'][0]['id']==root['id']
    assert client.post(f'/api/projets/{pid}/export.pptx',json={'revision':p['trame']['revision']}).status_code==422
    # La simple consultation/annulation ne touche rien.
    assert commentaires.lire(reglages,pid)==state
    d={'commentId':root['id'],'action':decision}
    if decision=='reassign':d['slideId']='sld-e7-active'
    if decision=='delete':
        assert client.put(url,json={'base':state['revision'],'action':'resolveOrphans','decisions':[d]}).status_code==422
        assert commentaires.lire(reglages,pid)==state;d['confirmed']=True
    r=client.put(url,json={'base':state['revision'],'action':'resolveOrphans','decisions':[d]});assert r.status_code==200,r.text
    resolved=r.json()
    if decision=='delete':assert not resolved['entries']
    elif decision=='trameOnly':assert all(c['exportDisposition']=='trameOnly' and c['target']['slideId']==old for c in resolved['entries'])
    else:assert all(c['target']=={'slideId':'sld-e7-active','elementId':None} and c['formerSlideName']=='Diapositive active synthétique' for c in resolved['entries'])
    plan,raw,_=export_service.preparer(reglages,p);assert raw and not plan.bloquant
    with zipfile.ZipFile(io.BytesIO(raw)) as z:assert any(n.startswith('ppt/comments/') for n in z.namelist())==(decision=='reassign')
    restored=client.put(url,json={'base':resolved['revision'],'action':'undo'}).json();assert restored['entries']==state['entries']
    redone=client.put(url,json={'base':restored['revision'],'action':'redo'}).json();assert redone['entries']==resolved['entries']
    assert projets.lire(reglages,pid)==p
    proof('orphan-'+decision+'.json',redone)

@pytest.mark.parametrize('decisions',[[],[{}],[{'commentId':[],'action':'delete'}],[{'commentId':'other','action':'reassign','slideId':'unknown'}]])
def test_invalid_orphan_decisions_change_nothing(reglages,tmp_path,client,decisions):
    p,state,_=orphan(reglages,tmp_path);url=f"/api/projets/{p['projectId']}/commentaires"
    r=client.put(url,json={'base':state['revision'],'action':'resolveOrphans','decisions':decisions});assert r.status_code==422
    assert commentaires.lire(reglages,p['projectId'])==state

def test_orphan_batch_is_atomic_when_second_decision_invalid(reglages,tmp_path,client):
    p=imported(reglages,tmp_path);state=commentaires.lire(reglages,p['projectId']);root=state['entries'][0]
    commentaires.modifier(reglages,p['projectId'],{'base':state['revision'],'action':'create','target':root['target'],'authorName':'Second auteur','text':'Autre fil'})
    draft=copy.deepcopy(p);draft['slides']=[{'slideId':'sld-e7-active','name':'Active','elements':[]}];draft.pop('sections',None)
    p=projets.enregistrer(reglages,p['projectId'],draft,'Test',p['trame']['revision']);state=commentaires.lire(reglages,p['projectId'])
    roots=[c for c in state['entries'] if c['parentId'] is None];decisions=[{'commentId':roots[0]['id'],'action':'delete','confirmed':True},{'commentId':roots[1]['id'],'action':'reassign','slideId':'unknown'}]
    r=client.put(f"/api/projets/{p['projectId']}/commentaires",json={'base':state['revision'],'action':'resolveOrphans','decisions':decisions});assert r.status_code==422
    assert commentaires.lire(reglages,p['projectId'])==state

def test_comments_revision_blocks_stale_download(reglages,tmp_path,client):
    p=imported(reglages,tmp_path);pid=p['projectId'];body={'revision':p['trame']['revision']}
    report=client.post(f'/api/projets/{pid}/export/rapport',json=body).json();state=commentaires.lire(reglages,pid)
    commentaires.modifier(reglages,pid,{'base':state['revision'],'action':'edit','commentId':state['entries'][0]['id'],'text':'Nouvelle version','authorName':'Test'})
    r=client.post(f'/api/projets/{pid}/export.pptx',json={**body,'commentRevision':report['commentaires']['revision'],'confirmations':report['confirmationsRequises']})
    assert r.status_code==409,r.text

@pytest.mark.parametrize('text',['Été et caractères accentués','x'*2000,'<script>texte</script>\n& < > "'])
def test_text_is_preserved_exactly(reglages,tmp_path,text):
    path=fixture(tmp_path/'long.pptx',text=text);_,b=conversion.convertir(reglages,path,None,path.name)
    assert b['_commentaires'][0]['text']==text

@pytest.mark.parametrize('text',['x'*2001,'\x00',''])
def test_invalid_import_text_is_never_truncated(reglages,tmp_path,text):
    path=fixture(tmp_path/'long.pptx',text='SAFE' if '\x00' in text else text)
    if '\x00' in text:
        with zipfile.ZipFile(path) as z:parts={n:z.read(n) for n in z.namelist()}
        name='ppt/comments/modernComment1.xml';parts[name]=parts[name].replace(b'SAFE',b'\x00')
        with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
            for n,b in parts.items():z.writestr(n,b)
    with pytest.raises(conversion.ErreurLecture,match='Commentaires PowerPoint'):conversion.convertir(reglages,path,None,path.name)
    assert not list((reglages.data_dir/'commentaires').glob('*.json'))

@pytest.mark.parametrize('mutation',['external','missing','doctype','doctype_utf16','author','duplicate','wrongslide','unknownpart','wrongcreation'])
def test_malformed_comment_package_is_rejected(reglages,tmp_path,mutation):
    from e7_fixture import NS,xml
    from lxml import etree as E
    path=fixture(tmp_path/'broken.pptx')
    with zipfile.ZipFile(path) as z:parts={n:z.read(n) for n in z.namelist()}
    name='ppt/comments/modernComment1.xml';cm=E.fromstring(parts[name])
    if mutation in ('external','missing'):
        r=E.fromstring(parts['ppt/slides/_rels/slide1.xml.rels']);node=r[-1]
        if mutation=='external':node.set('TargetMode','External');node.set('Target','https://example.invalid/forbidden.xml')
        else:node.set('Target','../comments/absent.xml')
        parts['ppt/slides/_rels/slide1.xml.rels']=xml(r)
    elif mutation=='doctype':parts[name]=b'<!DOCTYPE x [<!ENTITY leak SYSTEM "file:///not-read">]>'+parts[name].split(b'?>',1)[1]
    elif mutation=='doctype_utf16':parts[name]=('<?xml version="1.0" encoding="utf-16"?><!DOCTYPE cm [<!ENTITY x "y">]>'+parts[name].split(b'?>',1)[1].decode('utf-8')).encode('utf-16')
    elif mutation=='author':cm[0].set('authorId','unknown')
    elif mutation=='duplicate':cm.append(copy.deepcopy(cm[0]))
    elif mutation=='wrongslide':cm.find('.//{'+NS['pc']+'}sldMk').set('sldId','999')
    elif mutation=='wrongcreation':cm.find('.//{'+NS['ac']+'}spMk').set('creationId','{00000000-0000-4000-8000-000000000099}')
    elif mutation=='unknownpart':
        r=E.fromstring(parts['ppt/slides/_rels/slide1.xml.rels']);r.remove(r[-1]);parts['ppt/slides/_rels/slide1.xml.rels']=xml(r)
    if mutation in ('author','duplicate','wrongslide','wrongcreation'):parts[name]=xml(cm)
    with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
        for n,b in parts.items():z.writestr(n,b)
    with pytest.raises(conversion.ErreurLecture):conversion.convertir(reglages,path,None,path.name)

def test_import_creation_failure_rolls_back_comment_file(reglages,tmp_path,monkeypatch):
    path=fixture(tmp_path/'source.pptx');p,b=conversion.convertir(reglages,path,None,path.name)
    def broken(*a,**kw):raise RuntimeError('synthetic storage failure')
    monkeypatch.setattr(projets,'creer',broken)
    with pytest.raises(RuntimeError):commentaires.creer_import(reglages,p,'Test',b['_commentaires'])
    assert not (reglages.data_dir/'commentaires'/(p['projectId']+'.json')).exists()

@pytest.mark.parametrize('sid',[None,[],{},True,'unknown'])
def test_invalid_reassign_target_is_422_not_500(reglages,tmp_path,client,sid):
    p,state,_=orphan(reglages,tmp_path)
    r=client.put(f"/api/projets/{p['projectId']}/commentaires",json={'base':state['revision'],'action':'resolveOrphans','decisions':[{'commentId':state['entries'][0]['id'],'action':'reassign','slideId':sid}]})
    assert r.status_code==422 and commentaires.lire(reglages,p['projectId'])==state

def test_non_exportable_commented_object_blocks_instead_of_losing_anchor(reglages,enregistrer):
    p=fixture_projet();p['slides'][0]['elements'].append({'elementId':'image-e7-empty','kind':'image','name':'Image sans rendu',
      'layout':{'x':.1,'y':.1,'width':.2,'height':.2,'rotation':0},'locked':False,'detection':{'detected':False,'origin':'pptx-import'},'bindings':[],
      'content':{'src':None,'alt':'Sans rendu','fileName':None},'style':{}})
    p=enregistrer(p);state=commentaires.modifier(reglages,p['projectId'],{'base':0,'action':'create','target':{'slideId':p['slides'][0]['slideId'],'elementId':'image-e7-empty'},'text':'Ancrage à préserver','authorName':'Test'})
    plan,data,_=export_service.preparer(reglages,p);assert data is None and plan.bloquant
    assert commentaires.lire(reglages,p['projectId'])==state

def test_project_and_comments_snapshots_do_not_mix(reglages,tmp_path):
    p=imported(reglages,tmp_path);draft=copy.deepcopy(p);draft['name']='Version suivante'
    projets.enregistrer(reglages,p['projectId'],draft,'Test',p['trame']['revision'])
    with pytest.raises(projets.Conflit):export_service.preparer(reglages,p)

def test_no_comments_and_source_integrity(reglages,tmp_path):
    path=fixture(tmp_path/'source.pptx');before=path.read_bytes();conversion.convertir(reglages,path,None,path.name);assert path.read_bytes()==before
    from pptx import Presentation
    no=tmp_path/'no-comments.pptx';p=Presentation();p.slides.add_slide(p.slide_layouts[6]);p.save(str(no))
    project,b=conversion.convertir(reglages,no,None,no.name);assert b['_commentaires']==[]
    project=commentaires.creer_import(reglages,project,'Test',[]);plan,data,_=export_service.preparer(reglages,project);assert data and not plan.bloquant
    with zipfile.ZipFile(io.BytesIO(data)) as z:assert not any(n.startswith('ppt/comments/') for n in z.namelist())

@pytest.mark.parametrize('stamp,bias,expected',[('2026-11-05T16:00:00',-60,'2026-11-05T15:00:00+00:00'),('2026-11-05T16:00:00',120,'2026-11-05T18:00:00+00:00'),('2026-11-05T16:00:00Z',-60,'2026-11-05T16:00:00+00:00')])
def test_classic_timezone_bias_is_applied_to_naive_dates(reglages,tmp_path,stamp,bias,expected):
    from e7_fixture import NS,sub,xml
    from lxml import etree as E
    path=fixture(tmp_path/'time.pptx','classic')
    with zipfile.ZipFile(path) as z:parts={n:z.read(n) for n in z.namelist()}
    name='ppt/comments/comment1.xml';root=E.fromstring(parts[name]);cm=root[0];cm.set('dt',stamp)
    sub(sub(sub(cm,'p:extLst'),'p:ext',uri='{C676402C-5697-4E1C-873F-D02D1690AC5C}'),'p15:threadingInfo',timeZoneBias=bias)
    parts[name]=xml(root)
    with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
        for n,b in parts.items():z.writestr(n,b)
    assert conversion.convertir(reglages,path,None,path.name)[1]['_commentaires'][0]['createdAt']==expected

@pytest.mark.parametrize('kind',['modern','classic'])
def test_conservation_uses_store_edits_and_deletions_without_original_duplicates(reglages,tmp_path,kind):
    from test_export_conservation import DEPOT
    path=fixture(tmp_path/'source.pptx',kind);source=path.read_bytes()
    depot=reglages.depots/DEPOT;depot.mkdir(parents=True);(depot/'source.pptx').write_bytes(source)
    (depot/'manifeste.json').write_text(json.dumps({'id':DEPOT,'fichier':'source.pptx','etat':'pret'}),encoding='utf-8')
    p,b=conversion.convertir(reglages,path,None,path.name);p['trame']={'depot_id':DEPOT}
    p=commentaires.creer_import(reglages,p,'Test synthétique',b['_commentaires']);state=commentaires.lire(reglages,p['projectId']);root=state['entries'][0]
    state=commentaires.modifier(reglages,p['projectId'],{'base':state['revision'],'action':'edit','commentId':root['id'],'authorName':'Éditeur synthétique','text':'Magasin TRAME : référence officielle'})
    plan,raw,_=export_service.preparer(reglages,p);assert raw and not plan.bloquant and plan.mode=='conservation'
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names=[n for n in z.namelist() if n.startswith('ppt/comments/') and n.endswith('.xml')]
        assert len(names)==1 and 'référence officielle' in z.read(names[0]).decode('utf-8')
        assert 'Commentaire synthétique' not in z.read(names[0]).decode('utf-8')
    commentaires.modifier(reglages,p['projectId'],{'base':state['revision'],'action':'delete','commentId':root['id']})
    plan,empty,_=export_service.preparer(reglages,p);assert empty and not plan.bloquant and plan.mode=='conservation'
    with zipfile.ZipFile(io.BytesIO(empty)) as z:assert not any(n.startswith('ppt/comments/') for n in z.namelist())
    assert (depot/'source.pptx').read_bytes()==source
