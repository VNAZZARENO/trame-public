"""P11-08 — point d'ancrage temporel (PIT) automatique : côté serveur.

Aucun moteur de dates ici : l'ancre est `regles_dates.date_paris()` (Europe/Paris, horloge injectable par `ancre_transaction` ou en
remplaçant `_aujourd_hui_paris`) et les dates demandées sont celles de `regles_dates.date_demandee` (miroir de table-data.js).
- `derniere_actualisation` : project.reportingDate n'est plus un PIT saisi mais la métadonnée « date de référence de la dernière
  actualisation COMPLÈTE réussie » ; une présentation sans marqueur `pitContract` porte une ancienne date MANUELLE, jamais prise pour
  une preuve d'actualisation (None).
- `automatisations` / `avertissement` (arbitrage C2, V154 D3) : état de CHAQUE automatisation datée (à jour, périmée, jamais actualisée,
  en erreur, date fixe) ; avertissement INFORMATIF à l'export si des relatives ne sont pas à jour. L'export reproduit les valeurs enregistrées :
  il ne lit aucune donnée, n'actualise rien, ne modifie pas le modèle et n'invente aucune date d'observation.
"""
from __future__ import annotations

PIT_CONTRAT = "trame-pit-1"
RELATIVES = ("report", "ytd", "offset", "latest", "calendar")   # `latest` : date demandée = ancre ; `calendar` : date interne, y compris future
ETATS = ("a_jour", "perimee", "jamais", "erreur", "fixe")


def _jour_valide(texte) -> bool:
    from . import regles_dates
    return regles_dates._jour(texte) is not None


def derniere_actualisation(projet: dict) -> str | None:
    if isinstance(projet, dict) and projet.get("pitContract") == PIT_CONTRAT and _jour_valide(projet.get("reportingDate")):
        return projet["reportingDate"]
    return None


def _fixe(regle: dict, periode_graphique: bool) -> bool:
    """Règle indépendante du PIT : date précise, fin FIXE d'une période de série de graphique, `end` fixe. Une ancienne `reference`
    ailleurs (cellule, texte, part) est inerte : la règle reste relative."""
    if regle.get("kind") == "fixed":
        return True
    if periode_graphique and isinstance(regle.get("reference"), str) and regle.get("kind") in ("offset", "ytd"):
        return True
    fin = regle.get("end")
    return isinstance(fin, dict) and fin.get("kind") == "fixed"


def _etat_liaison(b: dict, jour: str, periode_graphique: bool) -> str | None:
    """None : pas une automatisation DataLoader datée. Sinon un état de ETATS. Aucune date n'est inventée : sans observation enregistrée
    (graphique temporel, liaison jamais relue), l'automatisation relative est « jamais actualisée » (non vérifiable)."""
    from . import regles_dates
    regle, obs = b.get("dateRule"), b.get("observation")
    if not (b.get("seriesId") and isinstance(regle, dict)):
        return None
    # 08/12/2026 : série de graphique à début fixe SANS fin fixe, enregistrée avec sa fréquence : sa fin suit la date d'arrêté
    glissante = (periode_graphique and b.get("frequency") in regles_dates.FREQUENCES_GRAPHIQUE and regle.get("kind") == "fixed"
                 and not isinstance(regle.get("reference"), str))
    if _fixe(regle, periode_graphique) and not glissante:
        return "fixe"
    if regle.get("kind") not in RELATIVES and not glissante:
        return None
    if not isinstance(obs, dict) or not isinstance(obs.get("requested"), str):
        return "jamais"
    if not isinstance(obs.get("observed"), str) or not _jour_valide(obs["observed"]) or obs["observed"] > obs["requested"]:
        return "erreur"
    voulue = _voulue(b, jour, periode_graphique)
    if voulue is None:
        return "erreur"
    return "a_jour" if voulue == obs["requested"] else "perimee"


def _voulue(b: dict, jour: str, periode_graphique: bool) -> str | None:
    """Date que l'automatisation doit porter à `jour`. Série de graphique à période enregistrée avec sa fréquence (08/12/2026) :
    FIN de la période (son observation = fin demandée, dernière observation utilisée) ; sinon la date demandée par la règle."""
    from . import regles_dates
    if periode_graphique and b.get("frequency") in regles_dates.FREQUENCES_GRAPHIQUE:
        return regles_dates.periode_graphique(b["dateRule"], jour).get("fin")
    return regles_dates.date_demandee(b["dateRule"], jour).get("date")


def _champs_date(el: dict, slide_id, jour: str) -> list[dict]:
    """Champs date d'une zone de texte : valeur enregistrée comparée à la date demandée aujourd'hui."""
    from . import regles_dates
    out = []
    for p in (el.get("content") or {}).get("paragraphs") or []:
        for run in p.get("runs") or []:
            f = run.get("field") if isinstance(run, dict) else None
            if not (isinstance(f, dict) and isinstance(f.get("format"), dict) and f["format"].get("kind") == "date"
                    and isinstance(f.get("dateRule"), dict)):
                continue
            regle = f["dateRule"]
            if _fixe(regle, False):
                etat = "fixe"
            elif regle.get("kind") not in RELATIVES:
                continue
            else:
                voulue = regles_dates.date_demandee(regle, jour)
                if "date" not in voulue:
                    etat = "erreur"
                elif f.get("value") is None:
                    etat = "jamais"
                else:
                    etat = "a_jour" if f["value"] == voulue["date"] else "perimee"
            out.append({"slideId": slide_id, "elementId": el.get("elementId"), "bindingId": None, "famille": "text-date",
                        "label": "champ date", "etat": etat, "enregistree": f.get("value"),
                        "voulue": None if etat == "fixe" else regles_dates.date_demandee(regle, jour).get("date")})
    return out


def _benchmark(el: dict, slide_id, jour: str) -> dict:
    """P11-36 : un benchmark synthétique = une automatisation (état de son DERNIER CALCUL enregistré ; jamais « à jour » si partiel)."""
    from . import benchmark
    cfg = el["content"]["benchmark"]
    etat = benchmark.etat(cfg, jour)
    calc = cfg.get("calc") if isinstance(cfg.get("calc"), dict) else {}
    return {"slideId": slide_id, "elementId": el.get("elementId"), "bindingId": None, "famille": "benchmark",
            "label": f"benchmark synthétique {cfg.get('name')}" + (" (partiel)" if etat == "erreur" and calc else ""), "etat": etat,
            "enregistree": calc.get("pit"), "voulue": jour if benchmark.relative(cfg) and etat != "fixe" else None}


def automatisations(projet: dict, jour: str | None = None) -> list[dict]:
    """Toutes les automatisations datées du projet avec leur état (lecture seule). Objets reliés à Excel ignorés (statut propre)."""
    from . import regles_dates
    jour = jour or regles_dates.ancre_projet(projet)
    out = []
    for slide in projet.get("slides") or []:
        for el in slide.get("elements") or []:
            if not isinstance(el, dict) or isinstance(el.get("excelLink"), dict):
                continue
            erreurs = set()
            if el.get("kind") == "table":   # formule en erreur : sa liaison source est « en erreur »
                for ligne in (el.get("content") or {}).get("rows") or []:
                    for cell in (ligne.get("cells") or {}).values():
                        f = cell.get("formula") if isinstance(cell, dict) else None
                        if isinstance(f, dict) and f.get("state") == "error":
                            erreurs.add(f.get("sourceBindingId") or cell.get("bindingId"))
            for b in el.get("bindings") or []:
                if not isinstance(b, dict):
                    continue
                etat = _etat_liaison(b, jour, el.get("kind") == "chart" and b.get("role") == "series" and not b.get("performance"))
                if etat is None:
                    continue
                if b.get("bindingId") in erreurs and etat != "fixe":
                    etat = "erreur"
                obs = b.get("observation")
                out.append({"slideId": slide.get("slideId"), "elementId": el.get("elementId"), "bindingId": b.get("bindingId"),
                            "famille": el.get("kind"), "label": b.get("label") or b.get("bindingId"), "etat": etat,
                            "enregistree": obs.get("requested") if isinstance(obs, dict) else None,
                            "voulue": None if etat == "fixe" else _voulue(b, jour, el.get("kind") == "chart" and b.get("role") == "series"
                                                                         and not b.get("performance"))})
            if el.get("kind") == "text":
                out.extend(_champs_date(el, slide.get("slideId"), jour))
            if el.get("kind") == "chart" and isinstance((el.get("content") or {}).get("benchmark"), dict):   # P11-36
                out.append(_benchmark(el, slide.get("slideId"), jour))
    return out


def a_actualiser(projet: dict, jour: str | None = None) -> list[dict]:
    """Automatisations relatives périmées (date demandée enregistrée différente de celle d'aujourd'hui, Paris)."""
    return [x for x in automatisations(projet, jour) if x["etat"] == "perimee"]


def _fr(jour: str | None) -> str:
    return f"{jour[8:10]}/{jour[5:7]}/{jour[:4]}" if jour else "aucune enregistrée"


def avertissement(projet: dict, jour: str | None = None) -> dict | None:
    """{niveau, code, message, slideId, elementId, detail} ou None (tout est à jour ou à date fixe). Informatif : jamais bloquant."""
    from . import regles_dates
    jour = jour or regles_dates.ancre_projet(projet)
    tout = automatisations(projet, jour)
    n = {e: [x for x in tout if x["etat"] == e] for e in ETATS}
    if not (n["perimee"] or n["jamais"] or n["erreur"]):
        return None
    cites = n["perimee"] + n["jamais"] + n["erreur"]
    noms = ", ".join(str(x["label"]) for x in cites[:3]) + (" …" if len(cites) > 3 else "")
    d = {e: len(n[e]) for e in ETATS}
    return {"niveau": "info", "code": "donnees-a-actualiser", "slideId": None, "elementId": None, "detail": d,
            "message": (f"Automatisations relatives à actualiser ({noms}) : {d['perimee']} périmée(s) (calculée(s) à une date de référence antérieure "
                        f"à aujourd'hui à Paris, {_fr(jour)}), {d['jamais']} jamais actualisée(s) ou sans date enregistrée, {d['erreur']} en erreur ; "
                        f"{d['a_jour']} à jour, {d['fixe']} à date fixe. L'export reproduit les valeurs enregistrées et n'actualise rien. "
                        f"Dernière actualisation complète : {_fr(derniere_actualisation(projet))}. "
                        f"Actualisez les données liées dans TRAME pour les mettre à jour.")}
