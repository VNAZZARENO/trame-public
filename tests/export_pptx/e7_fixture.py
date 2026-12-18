"""PPTX minimal synthétique indépendant de l'écrivain TRAME, formats Microsoft documentés."""
import io,zipfile
from lxml import etree as E
from pptx import Presentation
from pptx.util import Inches
from pptx.oxml.ns import qn

NS={'p':'http://schemas.openxmlformats.org/presentationml/2006/main','a':'http://schemas.openxmlformats.org/drawingml/2006/main',
 'p188':'http://schemas.microsoft.com/office/powerpoint/2018/8/main','pc':'http://schemas.microsoft.com/office/powerpoint/2013/main/command',
 'ac':'http://schemas.microsoft.com/office/drawing/2013/main/command','a16':'http://schemas.microsoft.com/office/drawing/2014/main',
 'p15':'http://schemas.microsoft.com/office/powerpoint/2012/main','r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}
AID='{00000000-0000-4000-8000-000000000001}';RID='{00000000-0000-4000-8000-000000000002}'
CID='{00000000-0000-4000-8000-000000000003}';SHID='{00000000-0000-4000-8000-000000000004}'
def sub(parent,tag,**attrs):
    prefix,local=tag.split(':');return E.SubElement(parent,'{'+NS[prefix]+'}'+local,{k:str(v) for k,v in attrs.items()})
def xml(n):return E.tostring(n,encoding='UTF-8',xml_declaration=True,standalone=True)
def fixture(path,kind='modern',text='Commentaire synthétique éè <script>',reply=True):
    prs=Presentation();s=prs.slides.add_slide(prs.slide_layouts[6]);sh=s.shapes.add_shape(1,Inches(1),Inches(1),Inches(3),Inches(1));sh.text='Objet synthétique E7'
    # Le style de thème implicite python-pptx contient un effet que l'import historique reprend en image.
    # Fixture native explicite : le test d'ancrage exige un objet réellement exportable, sans rendu LibreOffice.
    style=sh._element.find(qn('p:style'))
    if style is not None:sh._element.remove(style)
    prs.core_properties.author='TRAME synthétique';prs.core_properties.last_modified_by='TRAME synthétique'
    buf=io.BytesIO();prs.save(buf)
    with zipfile.ZipFile(buf) as z:parts={n:z.read(n) for n in z.namelist()}
    modern=kind=='modern';slide=E.fromstring(parts['ppt/slides/slide1.xml']);cn=next(n for n in slide.findall('.//p:cNvPr',NS) if n.get('id')==str(sh.shape_id))
    sub(sub(cn,'a:extLst'),'a:ext',uri='{FF2B5EF4-FFF2-40B4-BE49-F238E27FC236}')
    sub(cn.find('a:extLst/a:ext',NS),'a16:creationId',id=SHID)
    relbase='http://schemas.microsoft.com/office/2018/10/relationships/' if modern else NS['r']+'/'
    cmname='comments/modernComment1.xml' if modern else 'comments/comment1.xml';aname='authors.xml' if modern else 'commentAuthors.xml'
    rels=E.fromstring(parts['ppt/slides/_rels/slide1.xml.rels']);E.SubElement(rels,'{http://schemas.openxmlformats.org/package/2006/relationships}Relationship',Id='rIdE7',Type=relbase+'comments',Target='../'+cmname)
    if modern:
        sub(sub(sub(slide,'p:extLst'),'p:ext',uri='{6950BFC3-D8DA-4A85-94F7-54DA5524770B}'),'p188:commentRel',**{'{'+NS['r']+'}id':'rIdE7'})
        authors=E.Element('{'+NS['p188']+'}authorLst',nsmap={'p188':NS['p188']})
        for aid in (AID,RID):sub(authors,'p188:author',id=aid,name='Auteur synthétique',initials='AS',userId='synthetic@example.invalid',providerId='AD')
        roots=E.Element('{'+NS['p188']+'}cmLst',nsmap=NS);cm=sub(roots,'p188:cm',id=CID,authorId=AID,created='2026-11-05T10:00:00Z',status='active')
        anchor=sub(cm,'ac:deMkLst');sub(anchor,'pc:docMk');sub(anchor,'pc:sldMk',sldId=prs.slides._sldIdLst[0].get('id'));sub(anchor,'ac:spMk',id=sh.shape_id,creationId=SHID)
        nodes=[(cm,text)]
        if reply:nodes.append((sub(sub(cm,'p188:replyLst'),'p188:reply',id=RID,authorId=RID,created='2026-11-05T10:01:00Z'),'Réponse synthétique'))
        for node,t in nodes:
            body=sub(node,'p188:txBody');sub(body,'a:bodyPr');sub(body,'a:lstStyle');sub(sub(sub(body,'a:p'),'a:r'),'a:t').text=t
    else:
        authors=E.Element('{'+NS['p']+'}cmAuthorLst',nsmap={'p':NS['p']});sub(authors,'p:cmAuthor',id=0,name='Auteur synthétique',initials='AS',lastIdx=2,clrIdx=0)
        roots=E.Element('{'+NS['p']+'}cmLst',nsmap=NS)
        for idx,t in [(1,text)]+([(2,'Réponse synthétique')] if reply else []):
            cm=sub(roots,'p:cm',authorId=0,dt='2026-11-05T10:00:00Z',idx=idx);sub(cm,'p:pos',x=100,y=100);sub(cm,'p:text').text=t
            if idx==2:
                threading=sub(sub(sub(cm,'p:extLst'),'p:ext',uri='{C676402C-5697-4E1C-873F-D02D1690AC5C}'),'p15:threadingInfo',timeZoneBias=0)
                sub(threading,'p15:parentCm',authorId=0,idx=1)
    parts['ppt/slides/slide1.xml']=xml(slide);parts['ppt/slides/_rels/slide1.xml.rels']=xml(rels);parts['ppt/'+aname]=xml(authors);parts['ppt/'+cmname]=xml(roots)
    rels=E.fromstring(parts['ppt/_rels/presentation.xml.rels']);E.SubElement(rels,'{http://schemas.openxmlformats.org/package/2006/relationships}Relationship',Id='rIdE7Authors',Type=relbase+('authors' if modern else 'commentAuthors'),Target=aname);parts['ppt/_rels/presentation.xml.rels']=xml(rels)
    types=E.fromstring(parts['[Content_Types].xml'])
    for name,ctype in [(aname,'application/vnd.ms-powerpoint.authors+xml' if modern else 'application/vnd.openxmlformats-officedocument.presentationml.commentAuthors+xml'),(cmname,'application/vnd.ms-powerpoint.comments+xml' if modern else 'application/vnd.openxmlformats-officedocument.presentationml.comments+xml')]:E.SubElement(types,'{http://schemas.openxmlformats.org/package/2006/content-types}Override',PartName='/ppt/'+name,ContentType=ctype)
    parts['[Content_Types].xml']=xml(types)
    with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
        for n,b in parts.items():z.writestr(n,b)
    return path
