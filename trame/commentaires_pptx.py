"""P7-E7 : commentaires natifs, source unique TRAME ; aucun identifiant Microsoft conservé.

MS-PPTX §2.1.5/6, §2.16 et MS-ODRAWXML §2.29. Les XML ne sont jamais exécutés.
"""
from __future__ import annotations
import io,posixpath,re,zipfile
from datetime import datetime,timedelta,timezone
from uuid import UUID,uuid4,uuid5,NAMESPACE_URL
from lxml import etree as E
from pptx.opc.package import Part
from pptx.opc.packuri import PackURI

NS={'p':'http://schemas.openxmlformats.org/presentationml/2006/main','a':'http://schemas.openxmlformats.org/drawingml/2006/main',
 'm':'http://schemas.microsoft.com/office/powerpoint/2018/8/main','pc':'http://schemas.microsoft.com/office/powerpoint/2013/main/command',
 'ac':'http://schemas.microsoft.com/office/drawing/2013/main/command','a16':'http://schemas.microsoft.com/office/drawing/2014/main',
 'p15':'http://schemas.microsoft.com/office/powerpoint/2012/main','r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}
REL=NS['r']+'/';MODERN='http://schemas.microsoft.com/office/2018/10/relationships/'
AUTHOR_RELS={REL+'commentAuthors',MODERN+'authors'};COMMENT_RELS={REL+'comments',MODERN+'comments'}
CTRL=re.compile('[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]')

class CommentaireInvalide(ValueError):pass
def fail(message):raise CommentaireInvalide('Commentaires PowerPoint : '+message)
def q(tag):prefix,local=tag.split(':');return '{'+NS[prefix]+'}'+local
def sub(parent,tag,**attrs):return E.SubElement(parent,q(tag),{k:str(v) for k,v in attrs.items()})
def xml(node):return E.tostring(node,encoding='UTF-8',xml_declaration=True,standalone=True)
def guid(key):return '{'+str(uuid5(NAMESPACE_URL,'trame-e7:'+key)).upper()+'}'
def texte(value,maximum,label,empty=False):
    if not isinstance(value,str) or len(value)>maximum or CTRL.search(value) or not empty and not value.strip():fail(label+' invalide (maximum '+str(maximum)+' caractères).')
    return value
def date(value):
    try:
        value=texte(value,80,'date');d=datetime.fromisoformat(value.replace('Z','+00:00'))
        if d.tzinfo is None:d=d.replace(tzinfo=timezone.utc)
        return d.astimezone(timezone.utc).isoformat()
    except (ValueError,TypeError):fail('date invalide.')

def lire_xml(raw):
    if len(raw)>12*1024*1024 or re.search(rb'<!DOCTYPE|<!ENTITY',raw,re.I):fail('XML interdit ou trop volumineux.')
    try:
        root=E.fromstring(raw,E.XMLParser(resolve_entities=False,no_network=True,load_dtd=False,huge_tree=False))
        if root.getroottree().docinfo.doctype:fail('DOCTYPE interdit, quel que soit son encodage.')
        return root
    except E.XMLSyntaxError:fail('XML malformé.')

def _target(part,target):
    if not target or any(c in target for c in ('\\',':','?','#','%','\x00')):fail('relation dangereuse.')
    name=posixpath.normpath(target.lstrip('/') if target.startswith('/') else posixpath.join(posixpath.dirname(part),target))
    if not name.startswith('ppt/') or name.startswith('../'):fail('relation hors du package.')
    return name

def lire(chemin,project,mapping):
    """Lecture stricte, avant création du projet. mapping (rang slide, shape_id) -> elementId."""
    entries=[];seen=set();used=set();total=0;parsed={}
    try:z=zipfile.ZipFile(chemin if not isinstance(chemin,bytes) else io.BytesIO(chemin))
    except zipfile.BadZipFile:fail('archive illisible.')
    with z:
        names=z.namelist()
        if len(names)!=len(set(names)) or len(names)>100000:fail('parties dupliquées ou trop nombreuses.')
        def part(name):
            nonlocal total
            if name in parsed:return parsed[name]
            if name not in names:fail('relation vers une partie absente.')
            info=z.getinfo(name)
            if info.file_size>12*1024*1024:fail('partie XML trop volumineuse.')
            raw=z.read(name);total+=len(raw)
            if total>64*1024*1024:fail('commentaires et relations trop volumineux.')
            parsed[name]=lire_xml(raw);return parsed[name]
        def rels(name):
            path=posixpath.join(posixpath.dirname(name),'_rels',posixpath.basename(name)+'.rels')
            if path not in names:return {}
            result={}
            for r in part(path):
                ident=r.get('Id');kind=r.get('Type','')
                if not ident or ident in result:fail('identifiant de relation dupliqué.')
                if kind in AUTHOR_RELS|COMMENT_RELS and r.get('TargetMode','Internal')!='Internal':fail('relation de commentaire externe interdite.')
                result[ident]=(kind,r.get('Target'),r.get('TargetMode','Internal'))
            return result
        presentation=part('ppt/presentation.xml');pr=rels('ppt/presentation.xml');authors={}
        for kind,target,mode in pr.values():
            if kind not in AUTHOR_RELS:continue
            path=_target('ppt/presentation.xml',target);a=part(path);used.add(path)
            modern=kind==MODERN+'authors';expected=q('m:authorLst') if modern else q('p:cmAuthorLst')
            if a.tag!=expected:fail('liste des auteurs incohérente.')
            for author in a:
                key=(modern,author.get('id'))
                if not key[1] or key in authors:fail('auteur manquant ou dupliqué.')
                authors[key]=texte(author.get('name'),80,'nom de l’auteur')
        slides=presentation.findall('p:sldIdLst/p:sldId',NS)
        if len(slides)!=len(project['slides']):fail('ordre des diapositives incohérent.')
        now=datetime.now(timezone.utc).isoformat()
        for rank,(s,slide) in enumerate(zip(slides,project['slides']),1):
            relation=pr.get(s.get(q('r:id')))
            if not relation or relation[2]!='Internal':fail('relation de diapositive invalide.')
            name=_target('ppt/presentation.xml',relation[1]);sr=rels(name);pending=[];local={}
            for relid,(kind,target,mode) in sr.items():
                if kind not in COMMENT_RELS:continue
                path=_target(name,target)
                if path in used:fail('partie de commentaires partagée ou dupliquée.')
                used.add(path);root=part(path);modern=kind==MODERN+'comments'
                if root.tag!=(q('m:cmLst') if modern else q('p:cmLst')):fail('format de commentaires incohérent.')
                if modern:
                    relnodes=part(name).findall('.//m:commentRel',NS)
                    if len([n for n in relnodes if n.get(q('r:id'))==relid])!=1:fail('relation moderne de slide absente ou ambiguë.')
                for cm in root:
                    if cm.tag!=(q('m:cm') if modern else q('p:cm')):fail('élément de commentaire non pris en charge.')
                    rawid=cm.get('id') if modern else (cm.get('authorId'),cm.get('idx'))
                    globalkey=(modern,rawid)
                    if not rawid or globalkey in seen:fail('commentaire sans identifiant ou dupliqué.')
                    seen.add(globalkey)
                    target_el=None;origin={'format':'modern' if modern else 'classic'}
                    if modern:
                        anchors=cm.findall('ac:deMkLst',NS)+cm.findall('ac:txMkLst',NS)
                        leaves={next((n.get('id') for n in reversed(list(a.iter())) if n.tag in {q('ac:spMk'),q('ac:graphicFrameMk'),q('ac:picMk'),q('ac:cxnSpMk'),q('ac:grpSpMk')}),None) for a in anchors}
                        if len(leaves-{None})>1:fail('plusieurs objets distincts ciblés par un commentaire ; import refusé pour préserver ses associations.')
                        rawids=[n.get('id') for n in cm.iter() if n.tag in {q('ac:spMk'),q('ac:graphicFrameMk'),q('ac:picMk'),q('ac:cxnSpMk'),q('ac:grpSpMk')}]
                        # Dans un groupe, le dernier moniker désigne l'objet ciblé ; les précédents sont ses ancêtres.
                        if rawids:
                            try:
                                numeric_id=int(rawids[-1]);target_el=mapping.get((rank,numeric_id))
                                leaf=next(n for n in reversed(list(cm.iter())) if n.tag in {q('ac:spMk'),q('ac:graphicFrameMk'),q('ac:picMk'),q('ac:cxnSpMk'),q('ac:grpSpMk')})
                                cn=next((n for n in part(name).findall('.//p:cNvPr',NS) if n.get('id')==str(numeric_id)),None)
                                creation=None if cn is None else cn.find('.//a16:creationId',NS)
                                if creation is not None and leaf.get('creationId') and UUID(leaf.get('creationId'))!=UUID(creation.get('id')):fail('identifiants d’ancrage objet contradictoires.')
                            except (ValueError,TypeError):fail('ancrage objet invalide.')
                            if target_el is None:origin['anchor']='unavailable'
                        for mk in cm.findall('.//pc:sldMk',NS):
                            if mk.get('sldId')!=s.get('id'):fail('ancrage vers une autre slide.')
                    else:
                        pos=cm.find('p:pos',NS)
                        if pos is not None:
                            try:origin['position']={'x':int(pos.get('x')),'y':int(pos.get('y'))}
                            except (TypeError,ValueError):fail('position classique invalide.')
                    target_={'slideId':slide['slideId'],'elementId':target_el}
                    def record(node,parent=None):
                        if len(entries)>=1000:fail('1000 commentaires au maximum par présentation.')
                        author=authors.get((modern,node.get('authorId')))
                        if author is None:fail('auteur inconnu.')
                        if modern:
                            body=node.find('m:txBody',NS);paragraphs=[]
                            if body is not None:
                                for p in body.findall('a:p',NS):paragraphs.append(''.join('\n' if t.tag==q('a:br') else t.text or '' for t in p.iter() if t.tag in {q('a:t'),q('a:br')}))
                            value='\n'.join(paragraphs)
                        else:value=node.findtext('p:text',default='',namespaces=NS)
                        stamp=node.get('created' if modern else 'dt') or now
                        if not modern:
                            ti=node.find('p:extLst/p:ext/p15:threadingInfo',NS)
                            if ti is not None and ti.get('timeZoneBias') is not None:
                                try:
                                    bias=int(ti.get('timeZoneBias'));dt=datetime.fromisoformat(stamp.replace('Z','+00:00'))
                                    if abs(bias)>1440:fail('biais de fuseau classique invalide.')
                                    if dt.tzinfo is None:stamp=(dt+timedelta(minutes=bias)).replace(tzinfo=timezone.utc).isoformat()
                                except (ValueError,TypeError,OverflowError):fail('date ou fuseau classique invalide.')
                        entry={'id':'comment-'+uuid4().hex,'parentId':parent,'target':dict(target_),
                         'text':texte(value,2000,'texte'),'authorName':author,'createdAt':date(stamp),
                         'updatedAt':date(stamp),'resolved':node.get('status','active') in ('resolved','closed'),
                         'origin':dict(origin),'formerSlideName':slide.get('name') or 'Diapositive '+str(rank)}
                        entries.append(entry);return entry
                    entry=record(cm);local[rawid]=entry
                    if modern:
                        for reply in cm.findall('m:replyLst/m:reply',NS):
                            rkey=(True,reply.get('id'))
                            if not rkey[1] or rkey in seen:fail('réponse sans identifiant ou dupliquée.')
                            seen.add(rkey);record(reply,entry['id'])
                    else:
                        parent=cm.find('p:extLst/p:ext/p15:threadingInfo/p15:parentCm',NS)
                        if parent is not None:pending.append((entry,(parent.get('authorId'),parent.get('idx'))))
            for entry,parent in pending:
                root=local.get(parent)
                if root is None:fail('réponse classique sans parent.')
                entry['parentId']=root['id']
            for entry,_ in pending:
                visited={entry['id']};root=next(c for c in entries if c['id']==entry['parentId'])
                while root['parentId']:
                    if root['id'] in visited:fail('cycle de réponses classiques.')
                    visited.add(root['id']);root=next((c for c in entries if c['id']==root['parentId']),None)
                    if root is None:fail('parent de réponse inconnu.')
                if root['id']==entry['id']:fail('cycle de réponses classiques.')
                entry['parentId']=root['id'];entry['target']=dict(root['target'])
        # Une partie de commentaire non reliée ne doit pas être perdue silencieusement.
        ct=part('[Content_Types].xml')
        declared={n.get('PartName','').lstrip('/') for n in ct if n.get('ContentType','') in {
          'application/vnd.ms-powerpoint.comments+xml','application/vnd.openxmlformats-officedocument.presentationml.comments+xml'}}
        if declared-used:fail('commentaires non rattachés à une diapositive.')
    return entries

def _creation(shape,key):
    cn=shape._element.find('.//'+q('p:cNvPr'))
    if cn is None:fail('objet sans identifiant PowerPoint.')
    el=cn.find('a:extLst',NS)
    if el is None:el=sub(cn,'a:extLst')
    existing=el.find('.//a16:creationId',NS)
    if existing is None:existing=sub(sub(el,'a:ext',uri='{FF2B5EF4-FFF2-40B4-BE49-F238E27FC236}'),'a16:creationId',id=guid(key))
    return cn.get('id'),existing.get('id')

def ecrire(prs,project,entries,slides,shapes,kind='modern'):
    """Écrit un seul format par fichier. Les parties originales ne sont jamais recopiées."""
    if kind not in ('modern','classic'):fail('format de sortie inconnu.')
    if not entries:return
    modern=kind=='modern';ns='m' if modern else 'p';authors={c['authorName']:i for i,c in enumerate(entries)}
    authorroot=E.Element(q('m:authorLst') if modern else q('p:cmAuthorLst'),nsmap=NS)
    for name,i in authors.items():
        if modern:sub(authorroot,'m:author',id=guid('author:'+name),name=name,initials='',userId='',providerId='')
        else:sub(authorroot,'p:cmAuthor',id=i,name=name,initials='',lastIdx=len(entries),clrIdx=i%8)
    package=prs.part.package;apath='/ppt/authors.xml' if modern else '/ppt/commentAuthors.xml'
    apart=Part(PackURI(apath),'application/vnd.ms-powerpoint.authors+xml' if modern else 'application/vnd.openxmlformats-officedocument.presentationml.commentAuthors+xml',package,xml(authorroot))
    prs.part.relate_to(apart,MODERN+'authors' if modern else REL+'commentAuthors')
    for rank,(sid,slide) in enumerate(slides.items(),1):
        roots=[c for c in entries if c['parentId'] is None and c['target']['slideId']==sid and c.get('exportDisposition')!='trameOnly']
        if not roots:continue
        root=E.Element(q(ns+':cmLst'),nsmap=NS);index=0;classic_ids={}
        for thread in roots:
            for c in [thread]+[r for r in entries if r['parentId']==thread['id']]:
                index+=1
                attrs={'authorId':guid('author:'+c['authorName']) if modern else str(authors[c['authorName']])}
                if modern:
                    attrs.update(id=guid(project['projectId']+':'+c['id']),created=c['createdAt'],status='resolved' if c.get('resolved') else 'active')
                    if c['parentId'] is None:
                        cm=sub(root,'m:cm',**attrs);eid=c['target']['elementId'];shape=shapes.get((sid,eid)) if eid else None
                        if eid and shape is None and any(s['slideId']==sid and any(e['elementId']==eid for e in s['elements']) for s in project['slides']):fail('l’objet commenté ne peut pas être écrit dans le PowerPoint ; corrigez cet objet avant export. Le commentaire reste conservé dans TRAME.')
                        anchor=sub(cm,'ac:deMkLst' if shape is not None else 'pc:sldMkLst');sub(anchor,'pc:docMk');sub(anchor,'pc:sldMk',sldId=slide.slide_id)
                        if shape is not None:
                            # Ancêtres de groupes puis moniker de l'objet entier, aucun ancrage de caractère/cellule.
                            for group in reversed(list(shape._element.iterancestors(q('p:grpSp')))):
                                cn=group.find('.//'+q('p:cNvPr'));sub(anchor,'ac:grpSpMk',id=cn.get('id'))
                            ident,creation=_creation(shape,project['projectId']+':'+sid+':'+eid)
                            tag={'graphicFrame':'graphicFrameMk','pic':'picMk','cxnSp':'cxnSpMk','grpSp':'grpSpMk'}.get(E.QName(shape._element).localname,'spMk')
                            sub(anchor,'ac:'+tag,id=ident,creationId=creation)
                        replies=sub(cm,'m:replyLst') if any(r['parentId']==c['id'] for r in entries) else None
                    else:
                        if replies is None:replies=sub(cm,'m:replyLst')
                        node=sub(replies,'m:reply',**attrs)
                    node=cm if c['parentId'] is None else node
                    body=sub(node,'m:txBody');sub(body,'a:bodyPr');sub(body,'a:lstStyle')
                    for line in c['text'].split('\n'):sub(sub(sub(body,'a:p'),'a:r'),'a:t').text=line
                else:
                    idx=entries.index(c)+1;attrs.update(idx=idx,dt=c['createdAt']);classic_ids[c['id']]=(attrs['authorId'],idx)
                    node=sub(root,'p:cm',**attrs);pos=(c.get('origin') or {}).get('position') or {'x':0,'y':0}
                    sub(node,'p:pos',**pos);sub(node,'p:text').text=c['text']
                    ti=sub(sub(sub(node,'p:extLst'),'p:ext',uri='{C676402C-5697-4E1C-873F-D02D1690AC5C}'),'p15:threadingInfo',timeZoneBias=0)
                    if c['parentId']:
                        a,i=classic_ids[c['parentId']];sub(ti,'p15:parentCm',authorId=a,idx=i)
        name='/ppt/comments/'+('modernComment' if modern else 'comment')+str(rank)+'.xml'
        cp=Part(PackURI(name),'application/vnd.ms-powerpoint.comments+xml' if modern else 'application/vnd.openxmlformats-officedocument.presentationml.comments+xml',package,xml(root))
        rel=slide.part.relate_to(cp,MODERN+'comments' if modern else REL+'comments')
        if modern:
            ext=slide._element.find('p:extLst',NS)
            if ext is None:ext=sub(slide._element,'p:extLst')
            sub(sub(ext,'p:ext',uri='{6950BFC3-D8DA-4A85-94F7-54DA5524770B}'),'m:commentRel',**{q('r:id'):rel})
