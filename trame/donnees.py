"""Catalogue des séries pour l'atelier, lu dans le DataLoader (lecture seule).

Une série de l'atelier est un couple (ticker, champ) d'un univers : identifiant
« univers|ticker|champ ». Le catalogue réunit, par univers, son nom, sa description et ses
étiquettes (thèmes, vocabulaire de config/labels.yaml du DataLoader), les membres (nom,
description, dates de validité) et la qualité par champ (période, fréquences estimées, tickers
sans donnée). Il est gardé en mémoire quelques minutes : la qualité d'un univers coûte jusqu'à
une vingtaine de secondes au premier appel du DataLoader.
"""
from __future__ import annotations

import threading
import time
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable
from urllib.parse import quote

FREQUENCES = {"quotidienne": "daily", "hebdomadaire": "weekly", "mensuelle": "monthly",
              "trimestrielle": "quarterly", "semestrielle": "semiannual", "annuelle": "annual",
              "irrégulière": "irregular", "irreguliere": "irregular"}
SEPARATEUR = "|"

_cache: dict = {"quand": 0.0, "valeur": None, "generation": 0}
_verrou = threading.Lock()


def classification() -> dict:
    """Configuration TRAME seule, relue à la synchronisation, sans convention financière."""
    return json.loads(Path(__file__).with_name("catalogue_classification.json").read_text(encoding="utf-8"))


def identifiant(univers: str, ticker: str, champ: str) -> str:
    return SEPARATEUR.join((univers, ticker, champ))


def decouper(serie_id: str) -> tuple[str, str, str] | None:
    morceaux = serie_id.split(SEPARATEUR)
    return tuple(morceaux) if len(morceaux) == 3 and all(morceaux) else None


def _statut(u: dict) -> str:
    if not u.get("in_store"):
        return "unknown"
    if (u.get("last_run") or {}).get("status") in ("failed", "error"):
        return "error"
    age = u.get("data_age_bd")
    return "unknown" if age is None else "up_to_date" if age <= 3 else "stale"


def _borne(a: str | None, b: str | None, plus_tard: bool) -> str | None:
    valeurs = [v[:10] for v in (a, b) if v]
    return (max if plus_tard else min)(valeurs) if valeurs else None


def construire(appel: Callable[[str], object]) -> dict:
    """{universes, series} au format du POC (Universe, Series), à partir des réponses du DataLoader."""
    univers = appel("/universes")
    try:   # DataLoader antérieur aux étiquettes : on garde les ids comme libellés
        vocab = {l["id"]: l["libelle"] for l in appel("/labels")}
    except Exception:
        vocab = {}
    utiles = [u for u in univers if u.get("in_store")]

    def detail(u):
        nom = u["universe"]
        try:
            return nom, appel(f"/universes/{nom}/members"), appel(f"/universes/{nom}/quality?layer=raw"), None
        except Exception as exc:   # un univers en panne n'empêche pas les autres de s'afficher
            return nom, [], [], str(exc)

    with ThreadPoolExecutor(max_workers=6) as pool:
        details = {nom: (membres, qualite, erreur) for nom, membres, qualite, erreur in pool.map(detail, utiles)}

    sortie_univers, sortie_series = [], []
    for u in univers:
        nom = u["universe"]
        ids = list(u.get("labels") or [])
        membres, qualite, erreur = details.get(nom, ([], [], None))
        statut = "error" if erreur else _statut(u)
        fin_run = (u.get("last_run") or {}).get("finished_at")
        series = []
        for champ in qualite:
            absents = set(champ.get("missing_active") or [])
            for m in membres:
                if m.get("status") != "active" or m["ticker"] in absents:
                    continue
                debut = _borne(m.get("first_valid"), champ.get("first_date"), plus_tard=True)
                fin = _borne(m.get("last_valid"), champ.get("last_date"), plus_tard=False)
                series.append({
                    "seriesId": identifiant(nom, m["ticker"], champ["field"]),
                    "ticker": m["ticker"], "field": champ["field"],
                    "label": f"{m.get('name') or m['ticker']} · {champ['field']}",
                    "description": m.get("description") or None,
                    "universeId": nom, "universeLabels": ids, "isMock": False,
                    "metadata": {"updateFrequency": FREQUENCES.get(champ.get("update_frequency") or ""),
                                 "observationFrequency": FREQUENCES.get(champ.get("frequency") or ""),
                                 "coverageStart": debut, "coverageEnd": fin, "lastRefreshAt": fin_run,
                                 "currency": None, "unit": None,
                                 "source": f"DataLoader · {nom} · {champ['field']}", "dataStatus": statut},
                    "samplePoints": []})
        debuts = [s["metadata"]["coverageStart"] for s in series if s["metadata"]["coverageStart"]]
        fins = [s["metadata"]["coverageEnd"] for s in series if s["metadata"]["coverageEnd"]]
        sortie_univers.append({"universeId": nom, "label": u.get("name") or u.get("label") or nom,
                               "description": f"Lecture en échec : {erreur}" if erreur else (u.get("description") or None),
                               "labels": [{"id": i, "libelle": vocab.get(i, i)} for i in ids],
                               "isMock": False, "seriesCount": len(series), "lastUpdateAt": fin_run,
                               "catalogueStatus": "error" if erreur else "ready",
                               "coverageStart": min(debuts) if debuts else None, "coverageEnd": max(fins) if fins else None,
                               "updateStatus": statut})
        sortie_series.extend(series)
    return {"universes": sortie_univers, "series": sortie_series, "classification": classification(),
            "lu_le": time.strftime("%Y-%m-%dT%H:%M:%S")}


def catalogue(appel: Callable[[str], object], duree: int, forcer: bool = False) -> dict:
    generation = _cache["generation"]
    with _verrou:
        if _cache["valeur"] is not None and (_cache["generation"] != generation or
                (not forcer and time.monotonic() - _cache["quand"] < duree)):
            return _cache["valeur"]
        precedent = _cache["valeur"]
        try:
            valeur = construire(appel)
        except Exception as exc:
            if precedent is None:
                raise
            valeur = {**precedent, "sync": {**precedent["sync"], "status": "stale", "error": str(exc)}}
            _cache["valeur"] = valeur
            return valeur
        erreurs = {u["universeId"] for u in valeur["universes"] if u["catalogueStatus"] == "error"}
        if precedent and erreurs:
            anciens = {u["universeId"]: u for u in precedent["universes"]}
            valeur["universes"] = [
                {**anciens[u["universeId"]], "catalogueStatus": "error", "updateStatus": "error",
                 "description": u["description"]} if u["universeId"] in erreurs & anciens.keys() else u
                for u in valeur["universes"]]
            valeur["series"].extend(s for s in precedent["series"] if s["universeId"] in erreurs)
        valeur["sync"] = {"status": "partial" if erreurs else "ready",
                          "lastSuccessAt": valeur["lu_le"] if not erreurs else
                              (precedent or {}).get("sync", {}).get("lastSuccessAt"),
                          "error": "Certains univers sont indisponibles ; données connues conservées." if erreurs else None}
        _cache.update(quand=time.monotonic(), valeur=valeur, generation=_cache["generation"] + 1)
        return valeur


def vider_cache() -> None:
    with _verrou:
        _cache.update(quand=0.0, valeur=None, generation=_cache["generation"] + 1)


def points(appel: Callable[[str], object], serie_id: str, nombre: int, periodicite: str) -> list[dict]:
    """Derniers points d'une série : `periodicite` « mensuelle » garde la dernière valeur de chaque mois."""
    morceaux = decouper(serie_id)
    if morceaux is None:
        raise ValueError("Identifiant de série invalide.")
    univers, ticker, champ = morceaux
    brut = appel(f"/universes/{quote(univers)}/series?field={quote(champ)}&tickers={quote(ticker)}")
    if ticker not in (brut.get("tickers") or []):
        raise LookupError(f"{ticker} n'a pas de valeurs pour {champ} dans {univers}.")
    serie = [(d, v) for d, v in zip(brut["dates"], brut[ticker]) if v is not None]
    if periodicite == "mensuelle":
        par_mois: dict[str, tuple[str, float]] = {}
        for d, v in serie:
            par_mois[d[:7]] = (d, v)
        serie = list(par_mois.values())   # le mois en cours garde sa dernière valeur connue
    return [{"date": d, "value": v} for d, v in serie[-max(1, min(nombre, 5000)):]]
