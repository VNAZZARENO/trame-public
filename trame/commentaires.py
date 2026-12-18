"""Commentaires partagés, noms déclarés : aucune permission fondée sur l'auteur libre."""
from __future__ import annotations

import copy
import re
from datetime import datetime, timezone
from uuid import uuid4

from . import fichiers, projets


def _path(settings, pid):
    # Toujours appelé après projets.lire : l'identifiant a déjà été validé par le dépôt.
    if not projets.ID_PROJET.fullmatch(pid or ''):raise projets.ProjetInvalide('Identifiant de présentation invalide.')
    return settings.data_dir / 'commentaires' / (pid + '.json')

def _state(settings,pid):
    state=fichiers.lire_json(_path(settings,pid),{'revision':0,'entries':[]})
    if not isinstance(state,dict) or type(state.get('revision')) is not int or state['revision']<0 or not isinstance(state.get('entries'),list):raise projets.ProjetInvalide('Magasin de commentaires invalide ; aucune écriture effectuée.')
    return state
def _public(state):
    history=state.get('_history') or {}
    return {'revision':state['revision'],'entries':copy.deepcopy(state['entries']),
            'canUndo':bool(history.get('past')),'canRedo':bool(history.get('future'))}

def valider(entries):
    """Contrat additif du magasin (hors POC-2) ; jamais de données d'identité Microsoft."""
    from .commentaires_pptx import texte,date,CommentaireInvalide
    try:
        if not isinstance(entries,list) or len(entries)>1000:raise ValueError('1000 commentaires au maximum.')
        ids={}
        for c in entries:
            if not isinstance(c,dict) or not {'id','parentId','target','text','authorName','createdAt','updatedAt','resolved'}<=set(c) or set(c)-{'id','parentId','target','text','authorName','createdAt','updatedAt','resolved','editedByName','origin','formerSlideName','exportDisposition','likes'}:raise ValueError('Champs de commentaire inconnus ou manquants.')
            if not isinstance(c.get('id'),str) or not re.fullmatch(r'comment-[0-9a-f]{32}',c['id']) or c['id'] in ids:raise ValueError('Identifiant de commentaire invalide ou dupliqué.')
            ids[c['id']]=c
            for k,n in [('text',2000),('authorName',80)]:texte(c.get(k),n,k)
            for k in ('createdAt','updatedAt'):date(c.get(k))
            if type(c.get('resolved')) is not bool:raise ValueError('État de commentaire invalide.')
            t=c.get('target')
            if not isinstance(t,dict) or set(t)!={'slideId','elementId'}:raise ValueError('Cible invalide.')
            texte(t['slideId'],128,'diapositive cible')
            if t['elementId'] is not None:texte(t['elementId'],128,'objet cible')
            if 'editedByName' in c:texte(c['editedByName'],80,'auteur de modification')
            if 'formerSlideName' in c:texte(c['formerSlideName'],120,'ancienne diapositive')
            # P9-05 : réaction « pouce » = noms déclarés (même règle que authorName), facultative, jamais vide, sans doublon
            if 'likes' in c:
                if not isinstance(c['likes'],list) or not c['likes'] or len(c['likes'])>200:raise ValueError('Réactions invalides.')
                for nom in c['likes']:texte(nom,80,'réaction')
                if len(set(c['likes']))!=len(c['likes']):raise ValueError('Réaction en double.')
            if c.get('exportDisposition','include') not in ('include','trameOnly'):raise ValueError('Disposition export invalide.')
            if 'origin' in c:
                o=c['origin']
                if not isinstance(o,dict) or set(o)-{'format','anchor','position'} or o.get('format') not in ('modern','classic') or 'anchor' in o and o['anchor']!='unavailable':raise ValueError('Provenance invalide.')
                if 'position' in o and (not isinstance(o['position'],dict) or set(o['position'])!={'x','y'} or any(type(v) is not int or abs(v)>2147483647 for v in o['position'].values())):raise ValueError('Position invalide.')
        for c in entries:
            if c.get('parentId') is not None:
                if not isinstance(c['parentId'],str):raise ValueError('Parent invalide.')
                p=ids.get(c['parentId'])
                if p is None or p.get('parentId') is not None or p['id']==c['id'] or p['target']!=c['target']:raise ValueError('Fil ou réponse incohérent.')
    except (ValueError,TypeError,KeyError,CommentaireInvalide) as exc:raise projets.ProjetInvalide(str(exc)) from exc
    return entries

def creer_import(settings,project,author,entries):
    """Une création : commentaires préparés avant le projet ; rollback si sa création échoue."""
    valider(entries)
    if not entries:return projets.creer(settings,project,author)
    with fichiers.verrou(settings.data_dir):
        path=_path(settings,project['projectId'])
        if path.exists() or projets.lire(settings,project['projectId']) is not None:raise projets.Conflit('Projet d’import déjà existant.')
        path.parent.mkdir(parents=True,exist_ok=True)
        fichiers.ecrire_json(path,{'revision':1,'entries':entries})
        try:return projets.creer(settings,project,author)
        except Exception:
            fichiers.supprimer(path)
            raise


def lire(settings, pid):
    with fichiers.verrou(settings.data_dir):
        return _public(_state(settings,pid))


def modifier(settings, pid, body):
    with fichiers.verrou(settings.data_dir):
        project = projets.lire(settings, pid)
        if project is None:
            raise projets.ProjetInvalide('Présentation inconnue.')
        current = _state(settings, pid)
        if type(body.get('base')) is not int:
            raise projets.ProjetInvalide('Révision des commentaires requise.')
        if body['base'] != current['revision']:
            raise projets.Conflit('Les commentaires ont changé. Rechargez-les avant de réessayer ; votre saisie est conservée.')
        result = copy.deepcopy(current)
        entries = result['entries']
        action = body.get('action')
        now = datetime.now(timezone.utc).isoformat()
        history=result.setdefault('_history',{'past':[],'future':[]})
        if action in ('undo','redo'):
            source,dest=('past','future') if action=='undo' else ('future','past')
            if not history[source]:raise projets.ProjetInvalide('Aucune opération de commentaire à '+('annuler.' if action=='undo' else 'rétablir.'))
            history[dest].append(copy.deepcopy(entries));result['entries']=history[source].pop()
            valider(result['entries']);result['revision']+=1;fichiers.ecrire_json(_path(settings,pid),result);return _public(result)

        def text(key, maximum):
            value = body.get(key)
            if not isinstance(value, str) or not value.strip() or len(value) > maximum or '\x00' in value:
                raise projets.ProjetInvalide(f'{key} : texte de 1 à {maximum} caractères attendu.')
            return value.strip()

        if action == 'resolveOrphans':
            active={s['slideId'] for s in project['slides']}
            orphan={c['id']:c for c in entries if c['parentId'] is None and c['target']['slideId'] not in active and c.get('exportDisposition')!='trameOnly'}
            decisions=body.get('decisions')
            if not isinstance(decisions,list) or len(decisions)!=len(orphan):raise projets.ProjetInvalide('Une décision explicite par fil orphelin est requise.')
            done=set()
            for d in decisions:
                if not isinstance(d,dict) or set(d)-{'commentId','action','slideId','confirmed'} or not isinstance(d.get('commentId'),str) or d['commentId'] not in orphan or d['commentId'] in done:raise projets.ProjetInvalide('Décision orpheline invalide ou dupliquée.')
                done.add(d['commentId']);c=orphan[d['commentId']];thread=[e for e in entries if e['id']==c['id'] or e['parentId']==c['id']]
                if d.get('action')=='delete':
                    if d.get('confirmed') is not True:raise projets.ProjetInvalide('Suppression définitive : confirmation explicite requise.')
                    entries[:]=[e for e in entries if e not in thread]
                elif d.get('action')=='trameOnly':
                    for e in thread:e['exportDisposition']='trameOnly'
                elif d.get('action')=='reassign':
                    if not isinstance(d.get('slideId'),str) or d['slideId'] not in active:raise projets.ProjetInvalide('Choisissez une diapositive existante.')
                    chosen=next(s for s in project['slides'] if s['slideId']==d['slideId'])
                    for e in thread:e['target']={'slideId':d['slideId'],'elementId':None};e['exportDisposition']='include';e['updatedAt']=now;e['formerSlideName']=chosen.get('name') or 'Diapositive '+str(project['slides'].index(chosen)+1)
                else:raise projets.ProjetInvalide('Décision explicite requise : réaffecter, conserver ou supprimer.')
        elif action == 'create':
            if len(entries) >= 1000:
                raise projets.ProjetInvalide('1000 commentaires au maximum par présentation.')
            parent_id = body.get('parentId')
            if parent_id is not None:
                parent = next((c for c in entries if c['id'] == parent_id and c['parentId'] is None), None)
                if parent is None:
                    raise projets.ProjetInvalide('Fil de discussion inconnu.')
                target = copy.deepcopy(parent['target'])
            else:
                target = body.get('target')
                if not isinstance(target, dict) or set(target) != {'slideId', 'elementId'}:
                    raise projets.ProjetInvalide('Cible slide/objet requise.')
                slide = next((s for s in project['slides'] if s['slideId'] == target['slideId']), None)
                if slide is None or (target['elementId'] is not None and not any(e['elementId'] == target['elementId'] for e in slide['elements'])):
                    raise projets.ProjetInvalide('La cible a été supprimée. Choisissez une slide ou un objet existant.')
            entries.append({'id': 'comment-' + uuid4().hex, 'parentId': parent_id, 'target': target,
                            'text': text('text', 2000), 'authorName': text('authorName', 80),
                            'createdAt': now, 'updatedAt': now, 'resolved': False})
            if parent_id is None:entries[-1]['formerSlideName']=slide.get('name') or 'Diapositive '+str(project['slides'].index(slide)+1)
            elif parent.get('formerSlideName'):entries[-1]['formerSlideName']=parent['formerSlideName']
        else:
            comment = next((c for c in entries if c['id'] == body.get('commentId')), None)
            if comment is None:
                raise projets.ProjetInvalide('Commentaire inconnu.')
            if action == 'edit':
                comment['text'] = text('text', 2000)
                comment['updatedAt'] = now
                comment['editedByName'] = text('authorName', 80)
            elif action == 'resolve' and comment['parentId'] is None and type(body.get('resolved')) is bool:
                comment['resolved'] = body['resolved']; comment['updatedAt'] = now
            elif action == 'delete':
                entries[:] = [c for c in entries if c['id'] != comment['id'] and c['parentId'] != comment['id']]
            elif action == 'like' and type(body.get('liked')) is bool:
                # P9-05 : ajoute ou retire le nom déclaré ; une réaction n'est pas une modification du texte (updatedAt gardé)
                nom = text('authorName', 80)
                likes = [n for n in comment.get('likes', []) if n != nom] + ([nom] if body['liked'] else [])
                if likes:
                    comment['likes'] = likes
                else:
                    comment.pop('likes', None)
            elif action == 'reassign' and comment['parentId'] is None:
                sid=body.get('slideId')
                if not any(s['slideId']==sid for s in project['slides']):raise projets.ProjetInvalide('Diapositive cible inconnue.')
                chosen=next(s for s in project['slides'] if s['slideId']==sid)
                for e in entries:
                    if e['id']==comment['id'] or e['parentId']==comment['id']:e['target']={'slideId':sid,'elementId':None};e['exportDisposition']='include';e['updatedAt']=now;e['formerSlideName']=chosen.get('name') or 'Diapositive '+str(project['slides'].index(chosen)+1)
            else:
                raise projets.ProjetInvalide('Action de commentaire invalide.')
        valider(entries)
        history['past'].append(copy.deepcopy(current['entries']));history['past']=history['past'][-10:];history['future']=[]
        result['revision'] += 1
        _path(settings, pid).parent.mkdir(parents=True, exist_ok=True)
        fichiers.ecrire_json(_path(settings, pid), result)
        return _public(result)
