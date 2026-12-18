"""Contrat de transport Batch 04. Validation de structure, jamais évaluation de formules.
Activation de sauvegarde uniquement sur serveur explicitement configuré.
"""
import datetime as dt
import calendar
import math
import re

CONTRACT = 'trame-calc-1'
ERRORS = ('#NOM?', '#DIV/0!', '#REF!', '#VALEUR!', '#NOMBRE!', '#CYCLE!', '#DONNEE!', '#N/A', '#DATE!', '#SOURCE!')

def finite(v):
    try:return type(v) in (int,float) and math.isfinite(v)
    except OverflowError:return False
def integer(v):return finite(v) and int(v)==v
def day(v):
    try:return isinstance(v,str) and bool(re.fullmatch(r'(19|20|21)\d{2}-\d{2}-\d{2}',v)) and dt.date.fromisoformat(v).isoformat()==v
    except ValueError:return False

def shift_months(value,months):
    d=dt.date.fromisoformat(value);year,month=divmod(d.year*12+d.month-1-months,12);month+=1
    if not 1900<=year<=2199:return None
    last=calendar.monthrange(year,month)[1]
    n=last if d.day==calendar.monthrange(d.year,d.month)[1] else min(d.day,last)
    return dt.date(year,month,n).isoformat()

def requested(rule,reporting):
    if not isinstance(rule,dict):return None
    kind=rule.get('kind');reference=rule.get('reference') or reporting
    if kind=='fixed':return rule.get('date')
    if not day(reference):return None
    if kind=='report':return reference
    if kind=='ytd':return str(int(reference[:4])-1)+'-12-31'
    n=rule.get('n')
    if kind=='offset' and integer(n) and 0<=n<=10000:
        if rule.get('unit')=='days':return (dt.date.fromisoformat(reference)-dt.timedelta(days=int(n))).isoformat()
        if rule.get('unit') in ('months','years'):return shift_months(reference,int(n)*(12 if rule['unit']=='years' else 1))
    return None

CONFIRMATION_KIND='human-stale-observations'
def human_confirmation(p,node,bad):
    """P10.5-13 : confirmation humaine PONCTUELLE d'observations reelles plus anciennes que maxAgeDays (level-return-2).
    Ce n'est pas un booleen : c'est la copie exacte de ce qui a ete accepte (serie, regles de debut et de fin, ancre,
    bornes demandees / observees / valeurs). Toute difference avec la performance enregistree (nouvelle observation,
    autre regle, autre serie, autre valeur) la rend perimee : refus. Elle leve SEULEMENT le seuil d'anciennete ; futur,
    domaine, bornes distinctes et coherence regles / ancre restent controles. L'API agent ne peut ni la creer ni la
    modifier (agent_api._confirmations_fabriquees)."""
    c=p.get('confirmation')
    if not isinstance(c,dict) or set(c)!={'kind','seriesId','startRule','endRule','anchor','start','end'} or c.get('kind')!=CONFIRMATION_KIND:bad('confirmation invalide.');return False
    er=node.get('dateRule')
    er={k:v for k,v in er.items() if k!='reference'} if isinstance(er,dict) else None
    if (c['seriesId']!=node.get('seriesId') or c['startRule']!=p.get('startRule') or c['endRule']!=er or c['anchor']!=p.get('anchor')
            or c['start']!=p.get('start') or c['end']!=p.get('end')):bad('confirmation perimee : observations, serie ou regles modifiees.');return False
    return True

def performance_v2(p,node,bad):
    """P10-26 (contrat level-return-2) : bornes quelconques (reculs, YTD, dates fixes) ; l'ancre des règles variables est enregistrée (anchor) car
    elle est automatique (date du jour à Paris) et ne peut pas être redéduite des données. Seules protections : domaine mathématique, fraîcheur, futur."""
    if set(p)-{'confirmation'}!={'version','startRule','source','maxAgeDays','anchor','start','end'}:bad('structure performance invalide.');return
    confirmed='confirmation' in p and human_confirmation(p,node,bad)
    if not integer(p['maxAgeDays']) or not 0<=p['maxAgeDays']<=400:bad('seuil invalide.')
    s=p['source']
    if not isinstance(s,dict) or set(s)!={'kind','currency','distributions','sameSeries'}:bad('source invalide.')
    elif s['kind'] not in ('price_level','total_return_level','nav_level') or not isinstance(s['currency'],str) or not re.fullmatch(r'[A-Z]{3}|UNKNOWN',s['currency']) or s['distributions'] not in ('included','excluded','unknown') or s['sameSeries'] is not True:bad('qualification source invalide.')
    anchor=p['anchor']
    if not day(anchor):bad('ancre invalide.');return
    good=True
    for k in ('start','end'):
        b=p[k]
        if not isinstance(b,dict) or set(b)!={'requested','observed','value'} or not day(b['requested']) or not day(b['observed']) or b['observed']>b['requested'] or not finite(b['value']):bad('borne '+k+' invalide.');good=False
        elif b['requested']>anchor:bad('borne '+k+' postérieure à l’ancre (donnée future).');good=False
        elif not confirmed and integer(p['maxAgeDays']) and (dt.date.fromisoformat(b['requested'])-dt.date.fromisoformat(b['observed'])).days>p['maxAgeDays']:bad('borne trop ancienne.')
    if not good:return
    if p['start']['value']==0 or p['start']['observed']>=p['end']['observed']:bad('domaine des bornes invalide.')
    rule=p['startRule'];end_rule=node.get('dateRule')
    if not isinstance(rule,dict) or rule.get('kind') not in ('offset','ytd','fixed','report') or 'reference' in rule or not isinstance(end_rule,dict) or 'reference' in end_rule:bad('règles de bornes invalides.');return
    if p['start']['requested']!=requested(rule,anchor) or p['end']['requested']!=requested(end_rule,anchor) or p['start']['requested']>p['end']['requested']:bad('bornes incohérentes avec les règles et l’ancre.')

def errors(project):
    out=[];found=False
    def bad(message):out.append('Calculs : '+message)
    def walk(node):
        nonlocal found
        if isinstance(node,list):
            for v in node:walk(v)
        if not isinstance(node,dict):return
        if 'percentBasis' in node:
            found=True
            if node['percentBasis']!='fraction' or node.get('kind')!='percent':bad('percentBasis fraction réservé au pourcentage.')
        if 'formula' in node:
            found=True;f=node['formula']
            if not isinstance(f,dict) or set(f)!=({'expr','dialect','state','error','signature'} | ({'sourceBindingId'} if isinstance(f,dict) and 'sourceBindingId' in f else set())):bad('structure formula invalide.')
            else:
                if not isinstance(f['expr'],str) or not f['expr'].startswith('=') or len(f['expr'])>4096:bad('expression invalide.')
                if f['dialect']!='trame-fr-1' or f['state'] not in ('valid','error'):bad('dialecte ou état invalide.')
                if not isinstance(f['signature'],str) or not re.fullmatch(r'v1:[0-9a-f]{8}',f['signature']):bad('signature invalide.')
                if (f['state']=='valid' and f['error'] is not None) or (f['state']=='error' and f['error'] not in ERRORS):bad('erreur incohérente.')
                value=node.get('value')
                if f['state']=='valid' and not (finite(value) or isinstance(value,(str,bool))):bad('résultat valide attendu.')
                if f['state']=='error' and value is not None:bad('résultat en erreur doit être null.')
            if node.get('bindingId') is not None or set(node)!={'value','bindingId','formula'}:bad('cellule calculée incompatible avec une liaison directe ou des clés inconnues.')
        if 'performance' in node:
            found=True;p=node['performance']
            if isinstance(p,dict) and p.get('version')=='level-return-2':
                performance_v2(p,node,bad)
                end=p['end'] if isinstance(p.get('end'),dict) else {}
                if node.get('role') not in ('cell','series') or not node.get('seriesId') or node.get('observation')!={k:end.get(k) for k in ('requested','observed')} or not isinstance(node.get('dateRule'),dict):bad('liaison performance incohérente.')
            elif not isinstance(p,dict) or set(p)!={'version','period','source','maxAgeDays','start','end'}:bad('structure performance invalide.')
            else:
                if p['version']!='level-return-1' or p['period'] not in ('1M','3M','6M','YTD','1A'):bad('version ou période invalide.')
                if not integer(p['maxAgeDays']) or not 0<=p['maxAgeDays']<=400:bad('seuil invalide.')
                s=p['source']
                if not isinstance(s,dict) or set(s)!={'kind','currency','distributions','sameSeries'}:bad('source invalide.')
                elif s['kind'] not in ('price_level','total_return_level','nav_level') or not isinstance(s['currency'],str) or not re.fullmatch(r'[A-Z]{3}|UNKNOWN',s['currency']) or s['distributions'] not in ('included','excluded','unknown') or s['sameSeries'] is not True:bad('qualification source invalide.')
                good=True
                for k in ('start','end'):
                    b=p[k]
                    if not isinstance(b,dict) or set(b)!={'requested','observed','value'} or not day(b['requested']) or not day(b['observed']) or b['observed']>b['requested'] or not finite(b['value']):bad('borne '+k+' invalide.');good=False
                    elif integer(p['maxAgeDays']) and (dt.date.fromisoformat(b['requested'])-dt.date.fromisoformat(b['observed'])).days>p['maxAgeDays']:bad('borne trop ancienne.')
                if good and (p['start']['value']<=0 or p['end']['value']<0 or p['start']['observed']>=p['end']['observed']):bad('domaine des bornes invalide.')
                if good:
                    period=p['period'] if isinstance(p['period'],str) else ''
                    start=str(int(p['end']['requested'][:4])-1)+'-12-31' if period=='YTD' else shift_months(p['end']['requested'],{'1M':1,'3M':3,'6M':6,'1A':12}.get(period,0))
                    if p['start']['requested']!=start or p['end']['requested']!=requested(node.get('dateRule'),project.get('reportingDate')):bad('période ou règle de fin incohérente avec les bornes.')
                end=p['end'] if isinstance(p['end'],dict) else {}
                if node.get('role') not in ('cell','series') or not node.get('seriesId') or node.get('observation')!={k:end.get(k) for k in ('requested','observed')} or not isinstance(node.get('dateRule'),dict):bad('liaison performance incohérente.')
        for v in node.values():walk(v)
    walk(project)
    def obj(v):return v if isinstance(v,dict) else {}
    def array(v):return v if isinstance(v,list) else []
    def output(value,fmt,binding):
        p=binding.get('performance')
        if not isinstance(p,dict) or out:return
        expected=p['end']['value']/p['start']['value']-1
        if not finite(value) or not finite(expected) or abs(value-expected)>1e-12*max(1,abs(expected)):bad('valeur de performance incohérente avec les niveaux des deux bornes.')
        if fmt.get('kind')=='percent' and fmt.get('percentBasis')!='fraction':bad('performance : format pourcentage fraction requis.')
    for slide in array(project.get('slides')):
        for element in array(obj(slide).get('elements')):
            e=obj(element);content=obj(e.get('content'));style=obj(e.get('style'))
            by_id={b['bindingId']:b for b in array(e.get('bindings')) if isinstance(b,dict) and isinstance(b.get('bindingId'),str)}
            owners={}
            for row in array(content.get('rows')):
                for key,cell in obj(obj(row).get('cells')).items():
                    f=obj(obj(cell).get('formula'))
                    if 'sourceBindingId' not in f:continue
                    bid=f['sourceBindingId'];binding=by_id.get(bid) if isinstance(bid,str) else None
                    if project.get('formulaSourceContract')!='trame-source-1':bad('capacité source de formule requise.')
                    if e.get('kind')!='table' or not isinstance(bid,str) or not bid or not binding or binding.get('role')!='series' or not binding.get('seriesId') or not binding.get('performance'):bad('association source de formule invalide.')
                    else:owners[bid]=owners.get(bid,0)+1
                    rk=obj(row).get('rowKey');fmt=obj(obj(obj(style.get('cellStyles')).get(rk)).get(key)).get('format')
                    if not isinstance(fmt,dict):fmt=obj(obj(style.get('columnStyles')).get(key)).get('format')
                    if obj(fmt).get('kind')=='percent' and obj(fmt).get('percentBasis')!='fraction':bad('source de formule : pourcentage fraction requis.')
            for binding in array(e.get('bindings')):
                if isinstance(binding,dict) and binding.get('role')=='series' and binding.get('performance') and owners.get(binding.get('bindingId'))!=1:bad('source de formule : propriétaire unique requis.')
            for row in array(content.get('rows')):
                row=obj(row)
                for key,cell in obj(row.get('cells')).items():
                    cell=obj(cell);bid=cell.get('bindingId')
                    if not isinstance(bid,str) or bid not in by_id:continue
                    rk=row.get('rowKey') if isinstance(row.get('rowKey'),str) else ''
                    fmt=obj(obj(obj(style.get('cellStyles')).get(rk)).get(key)).get('format')
                    if not isinstance(fmt,dict):fmt=obj(obj(style.get('columnStyles')).get(key)).get('format')
                    output(cell.get('value'),obj(fmt),by_id[bid])
            for paragraph in array(content.get('paragraphs')):
                for run in array(obj(paragraph).get('runs')):
                    field=obj(obj(run).get('field'));bid=field.get('bindingId')
                    if isinstance(bid,str) and bid in by_id:output(field.get('value'),obj(field.get('format')),by_id[bid])
    if 'formulaSourceContract' in project and project['formulaSourceContract']!='trame-source-1':bad('contrat source inconnu.')
    marker=project.get('calculationContract')
    if (found or marker is not None) and marker!=CONTRACT:bad('marqueur calculationContract requis ou inconnu.')
    return out
