"""Export PowerPoint : point d'entrée unique des routes (contrôle préalable et fichier), sans logique d'export propre.

Lecture seule : projet ENREGISTRÉ, images du magasin par `projets.chemin_image`, PowerPoint d'origine du dépôt
(E4) chargé en mémoire. Aucune écriture disque, aucun appel au DataLoader.
"""
from __future__ import annotations

import logging
import io
import uuid
import zipfile
from dataclasses import dataclass
from typing import Callable

from pptx import Presentation

from . import export_plan as P
from . import export_pptx as X
from . import commentaires, fichiers, magasin, projets
from . import export_suivi
from .export_suivi import ExportAnnule

_journal = logging.getLogger("trame.export")


@dataclass
class Contexte:
    limites: P.Limites
    chemin_image: Callable | None = None
    source_pptx: bytes | None = None
    ecrire_tableau: Callable | None = None
    ecrire_graphique: Callable | None = None
    comment_entries: list | None = None
    comment_revision: int = 0
    comment_format: str = 'modern'
    comment_orphans: list | None = None
    suivi: object | None = None   # P10-02 : export_suivi.Suivi (progression et annulation), None = sans suivi


def limites(reglages) -> P.Limites:
    return P.Limites(reglages.export_taille_max, reglages.export_image_max, reglages.export_slides_max, reglages.export_objets_max)


def _source(reglages, projet: dict) -> bytes | None:
    """PowerPoint d'origine d'un projet importé (dépôt), ou None s'il est absent ou illisible."""
    depot_id = (projet.get("trame") or {}).get("depot_id")
    if projet.get("sourceKind") != "import" or not depot_id:
        return None
    dossier = magasin.dossier_depot(reglages, str(depot_id))
    chemin = None if dossier is None else dossier / "source.pptx"
    try:
        if chemin is None or not chemin.is_file() or chemin.stat().st_size > reglages.taille_max:
            return None
        octets = chemin.read_bytes()
        # Un préfixe ZIP ne prouve pas que le PowerPoint est lisible. Une source corrompue
        # suit E4 (avertissement + confirmation), au lieu de bloquer la reconstruction.
        Presentation(io.BytesIO(octets))
        return octets
    except Exception:
        return None


def _ecrivain(module: str, fonction: str):
    """Écrivain d'un genre livré par une TASK ultérieure (P6-25 tableaux, P6-26 graphiques), ou None."""
    try:
        return getattr(__import__(f"trame.{module}", fromlist=[fonction]), fonction)
    except ImportError:
        return None


def contexte(reglages, projet: dict) -> Contexte:
    return Contexte(limites(reglages), lambda nom: projets.chemin_image(reglages, nom), _source(reglages, projet),
                    _ecrivain("export_tableaux", "ecrire_tableau"), _ecrivain("export_graphiques", "ecrire_graphique"))


def genres(ctx: Contexte) -> tuple:
    return ("text", "shape", "image") + (("table",) if ctx.ecrire_tableau else ()) + (("chart",) if ctx.ecrire_graphique else ())


def preparer(reglages, projet: dict, comment_format='modern', comment_revision=None, suivi=None):
    """(plan exécuté, octets ou None, contexte) : le contrôle préalable EXÉCUTE l'export en mémoire, pour annoncer
    exactement ce que fera le fichier (objets écartés, avertissements des écrivains, taille).
    P10-02 : `suivi` (par défaut celui du fil d'export) reçoit les étapes réelles ; une annulation lève
    export_suivi.ExportAnnule (aucun fichier)."""
    suivi = suivi if suivi is not None else export_suivi.courant()
    if suivi is not None:
        suivi.marquer("preparation")
    ctx = contexte(reglages, projet)
    ctx.suivi = suivi
    erreurs = projets.erreurs(projet)
    plan = P.planifier(projet, ctx.source_pptx is not None if projet.get("sourceKind") == "import" else None, ctx.limites, genres(ctx))
    from . import export_graphiques as _G   # D8-B/C : un empilement ambigu bloque l'export AVANT toute production de fichier
    for d in _G.diagnostics_empilement(projet):
        plan.signaler("bloquant", "empilement-ambigu", d["message"], d["slideId"], d["elementId"])
    from . import pit as _pit   # P11-08 (C2) : avertissement INFORMATIF si des automatisations relatives ne sont pas à jour (aucun blocage, aucune actualisation)
    _a = _pit.avertissement(projet)
    if _a:
        plan.signaler("info", _a["code"], _a["message"])
    with fichiers.verrou(reglages.data_dir):
        actual=projets.lire(reglages,projet['projectId'])
        if actual is not None and (actual.get('trame') or {}).get('revision',0)!=(projet.get('trame') or {}).get('revision',0):raise projets.Conflit('La présentation a changé depuis le contrôle : relancez l’export.')
        state=commentaires.lire(reglages,projet['projectId'])
    ctx.comment_revision=state['revision'];ctx.comment_format=comment_format
    if comment_revision is not None and comment_revision!=state['revision']:raise projets.Conflit('Les commentaires ont changé depuis le contrôle : relancez l’export.')
    try:commentaires.valider(state['entries'])
    except projets.ProjetInvalide as exc:
        plan.signaler('bloquant','commentaires-invalides',str(exc));ctx.comment_entries=[];ctx.comment_orphans=[]
        return plan,None,ctx
    if comment_format not in ('modern','classic'):plan.signaler('bloquant','commentaires-format','Format de commentaires inconnu.')
    active={s['slideId']:s for s in projet['slides']}
    roots=[c for c in state['entries'] if c['parentId'] is None and c.get('exportDisposition')!='trameOnly']
    ctx.comment_orphans=[c for c in roots if c['target']['slideId'] not in active]
    if ctx.comment_orphans:plan.signaler('bloquant','commentaires-orphelins','Des commentaires concernent des diapositives supprimées : choisissez leur traitement avant export.')
    ids={c['id'] for c in roots if c['target']['slideId'] in active}
    ctx.comment_entries=[c for c in state['entries'] if c['id'] in ids or c['parentId'] in ids]
    if ctx.comment_entries:
        plan.signaler('info','commentaires-exportes',str(len(ctx.comment_entries))+' commentaire(s) et réponse(s), format '+comment_format+'.')
        if comment_format=='classic':plan.signaler('info','commentaires-classiques-ancrage','Format classique : positions sur la diapositive ; association à l’objet et état résolu conservés uniquement dans TRAME.')
        for c in roots:
            t=c['target'];s=active.get(t['slideId'])
            if s and t['elementId'] and not any(e['elementId']==t['elementId'] for e in s['elements']):plan.signaler('info','commentaire-objet-supprime','Objet supprimé : commentaire exporté sur sa diapositive, association originale conservée dans TRAME.',t['slideId'])
    # Ancien projet importé avant E7 : ne jamais effacer silencieusement les commentaires restés dans la source.
    if ctx.source_pptx and not state['revision']:
        with zipfile.ZipFile(io.BytesIO(ctx.source_pptx)) as source:
            if any(n.startswith('ppt/comments/') and n.endswith('.xml') for n in source.namelist()):
                plan.signaler('bloquant','commentaires-source-non-importes','Ce projet a été importé avant la prise en charge des commentaires. Réimportez sa source pour les intégrer au magasin TRAME ; le fichier original reste intact.')
    for e in erreurs[:20]:
        plan.signaler("bloquant", "projet-invalide", e)
    octets = None
    if not plan.bloquant:
        try:
            octets = X.ecrire(plan, projet, ctx)
        except X.ExportImpossible as exc:
            plan.signaler("bloquant", "export-impossible", str(exc))
        except ExportAnnule:   # P10-02 : arrêt demandé, jamais confondu avec une erreur interne
            raise
        except Exception:   # jamais de trace ni de chemin vers le client : identifiant de journal
            ident = uuid.uuid4().hex[:12]
            _journal.exception("export %s du projet %s", ident, projet.get("projectId"))
            plan.signaler("bloquant", "erreur-interne", f"Erreur inattendue pendant l'export (journal {ident}).")
    return plan, octets, ctx
