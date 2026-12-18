"""P11-24 : chemins OOXML numeriques natifs (M/L/C/Q/Z), sans rasterisation."""
import math
from lxml import etree

A='{http://schemas.openxmlformats.org/drawingml/2006/main}'
COMMANDES={'moveTo':('M',1),'lnTo':('L',1),'cubicBezTo':('C',3),'quadBezTo':('Q',2),'close':('Z',0)}
ARITES={v[0]:v[1]*2+1 for v in COMMANDES.values()}


def valide(paths):
    if not isinstance(paths,list) or not 1<=len(paths)<=64:return False
    total=0
    def nombre(x):return isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x) and abs(x)<=2147483647
    for path in paths:
        if not isinstance(path,dict) or set(path)!={'width','height','filled','stroked','commands'}:return False
        if not all(nombre(path[k]) and path[k]>0 for k in ('width','height')):return False
        if not all(isinstance(path[k],bool) for k in ('filled','stroked')):return False
        commands=path['commands']
        if not isinstance(commands,list) or not commands or not isinstance(commands[0],list) or commands[0][:1]!=['M']:return False
        total+=len(commands)
        if total>20000:return False
        for cmd in commands:
            if not isinstance(cmd,list) or not cmd or not isinstance(cmd[0],str) or len(cmd)!=ARITES.get(cmd[0]):return False
            if not all(nombre(v) for v in cmd[1:]):return False
    return True


def lire(forme):
    geom=forme._element.find('p:spPr/a:custGeom',{'p':'http://schemas.openxmlformats.org/presentationml/2006/main','a':A[1:-1]})
    if geom is None or any(len(geom.find(A+k)) for k in ('avLst','gdLst') if geom.find(A+k) is not None):return None
    paths=[]
    xfrm=forme._element.find('.//'+A+'xfrm')
    fh=xfrm is not None and xfrm.get('flipH') in ('1','true')
    fv=xfrm is not None and xfrm.get('flipV') in ('1','true')
    try:
        for path in geom.findall(A+'pathLst/'+A+'path'):
            w,h=int(path.get('w')),int(path.get('h'))
            if path.get('fill','norm') not in ('norm','none'):return None
            commands=[]
            for node in path:
                spec=COMMANDES.get(etree.QName(node).localname)
                if spec is None:return None
                pts=node.findall(A+'pt')
                if len(pts)!=spec[1]:return None
                cmd=[spec[0]]
                for pt in pts:
                    x,y=int(pt.get('x')),int(pt.get('y'))
                    cmd.extend([w-x if fh else x,h-y if fv else y])
                commands.append(cmd)
            paths.append({'width':w,'height':h,'filled':path.get('fill','norm')!='none',
                          'stroked':path.get('stroke','1') not in ('0','false'),'commands':commands})
    except (ValueError,TypeError):return None
    return paths if valide(paths) else None


def ecrire(sp_pr,paths):
    if not valide(paths):raise ValueError('Geometrie libre invalide')
    for node in list(sp_pr):
        if node.tag in (A+'prstGeom',A+'custGeom'):sp_pr.remove(node)
    geom=etree.Element(A+'custGeom')
    for tag in ('avLst','gdLst','ahLst','cxnLst'):etree.SubElement(geom,A+tag)
    etree.SubElement(geom,A+'rect',l='l',t='t',r='r',b='b')
    lst=etree.SubElement(geom,A+'pathLst')
    tags={v[0]:k for k,v in COMMANDES.items()}
    for path in paths:
        node=etree.SubElement(lst,A+'path',w=str(round(path['width'])),h=str(round(path['height'])),
                              fill='norm' if path['filled'] else 'none',stroke='1' if path['stroked'] else '0')
        for cmd in path['commands']:
            c=etree.SubElement(node,A+tags[cmd[0]])
            for i in range(1,len(cmd),2):etree.SubElement(c,A+'pt',x=str(round(cmd[i])),y=str(round(cmd[i+1])))
    # Geometrie avant le remplissage et le trait, dans l'ordre OOXML.
    xfrm=sp_pr.find(A+'xfrm');sp_pr.insert(list(sp_pr).index(xfrm)+1 if xfrm is not None else 0,geom)
