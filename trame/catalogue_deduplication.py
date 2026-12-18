"""Sélection de représentants du catalogue, uniquement sur preuves validées.

Aucun adaptateur DataLoader n'est branché : ses métadonnées locales ne suffisent
pas à établir l'équivalence financière ni les bornes par série et par champ.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Callable


def _dates(bornes: object) -> tuple[date, date] | None:
    if not isinstance(bornes, tuple) or len(bornes) != 2:
        return None
    try:
        debut, fin = (date.fromisoformat(v) for v in bornes)
    except (TypeError, ValueError):
        return None
    if (debut.isoformat(), fin.isoformat()) != bornes or debut > fin:
        return None
    return debut, fin


def selectionner_representants(
    series: list[dict], *,
    equivalence: Callable[[dict], tuple[str, ...] | None],
    historique: Callable[[dict], tuple[str, str] | None],
) -> list[dict]:
    """Retourne une vue filtrée, sans mutation ni lecture d'historique.

    Les adaptateurs doivent fournir une clé d'équivalence financière complète
    et validée (tous les discriminants pertinents), et les dates ISO des premières
    et dernières observations non nulles de CHAQUE série/champ. Ils renvoient None
    si la preuve manque, se contredit, ou si l'historique est vide. Un ticker,
    une description ou les bornes agrégées du catalogue ne sont pas des preuves.

    Si un membre d'un groupe ne peut être comparé, le groupe entier est conservé.
    Sinon : fin la plus récente, puis début le plus ancien, puis seriesId dans
    l'ordre lexical Unicode. L'ordre relatif des lignes retenues reste inchangé.
    Cette vue ne doit jamais remplacer le registre des séries ni les liaisons.
    """
    groupes: dict[tuple[str, ...], list[int]] = defaultdict(list)
    for i, serie in enumerate(series):
        cle = equivalence(serie)
        if isinstance(cle, tuple) and cle and all(isinstance(v, str) and v.strip() for v in cle):
            groupes[cle].append(i)

    masques = set()
    for indices in groupes.values():
        if len(indices) < 2:
            continue
        candidats, ids = [], set()
        for i in indices:
            sid = series[i].get("seriesId")
            bornes = _dates(historique(series[i]))
            if not isinstance(sid, str) or not sid.strip() or sid in ids or bornes is None:
                break
            ids.add(sid)
            debut, fin = bornes
            candidats.append(((-fin.toordinal(), debut.toordinal(), sid), i))
        else:
            gagnant = min(candidats)[1]
            masques.update(i for i in indices if i != gagnant)
    return [s for i, s in enumerate(series) if i not in masques]
