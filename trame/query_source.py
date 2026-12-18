"""Objets Query (09/12/2026, lot 1) : tableaux Trame importés d'une requête Query, lien `queryLink`.

Spec : docs/superpowers/specs/2026-12-09-objets-query-dans-trame-design.md. Règles :
- Un objet relié à Query est un VRAI tableau Trame : rendu, enregistré et exporté comme les autres. Ouvrir, éditer,
  exporter ne lisent jamais Query ; seuls l'import et l'actualisation demandée l'appellent (de serveur à serveur).
- Définition FIGÉE : le JSON de la requête est copié dans l'objet à l'import ; l'actualisation rejoue cette copie. Une
  modification dans Query ne s'applique qu'à « Reprendre la nouvelle version » (`reprendre`).
- Paramètres de l'objet : Fonds et Date, qui remplacent le périmètre et la date d'arrêté de la copie au moment de
  l'exécution (« presentation » = ancre de la présentation ou fonds de la slide modèle, « requete » = réglage de la requête).
- Une seule source d'automatisation par objet : ni `excelLink`, ni série du DataLoader.
- Lignes identifiées par une CLÉ (colonnes Query choisies à l'import, isin par défaut) : les cellules des colonnes
  libres suivent leur clé ; la saisie d'une ligne sortie du résultat est gardée dans `free.orphans`, jamais effacée.
- Refus plutôt que valeur inventée : colonne disparue, clé vide ou répétée, trop de lignes, Query en erreur → rien
  n'est remplacé, les dernières valeurs restent.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import re
import secrets
import threading
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timezone

import httpx

ID_AUTOMATISATION = re.compile(r"aql-[A-Za-z0-9_-]{1,64}")
ID_QUERY = re.compile(r"[A-Za-z0-9_-]{1,40}")
HEX64 = re.compile(r"[0-9a-f]{64}")
JOUR = re.compile(r"\d{4}-\d{2}-\d{2}")
CODE_FONDS = re.compile(r"[A-Z0-9_]{2,12}")
HEXA = re.compile(r"#[0-9A-Fa-f]{6}")
CLES = {"automationId", "kind", "source", "definition", "params", "mapping", "free", "lastRefresh", "protection", "bandes"}
OBLIGATOIRES = {"automationId", "kind", "source", "definition", "params", "mapping"}
LIGNES_MAX = 60            # lignes d'un tableau relié (une slide) ; au-delà : refus, filtrer ou limiter dans Query
COLONNES_MAX = 15
CLE_MAX = 3                # colonnes d'une clé composée
ORPHELINES_MAX = 200
DEFINITION_MAX = 64 * 1024
GENRES = {"table": "requete", "chart": "graphique"}          # type d'objet Trame → type de source Query
TYPES_VIZ = ("bar", "line", "pie", "scatter", "histogram")
REQUETES_MAX = 4                                             # requête de départ et jointures d'un graphique Visualize
TOLERANCE_JOURS = 5        # date servie jusqu'à 5 jours avant la date demandée (week-end, férié) : normal, comme Query
DELAI_JOB = 115            # s : Query coupe ses jobs à 110 s
MEMOIRE_COURTE, MEMOIRE_LONGUE = 300, 24 * 3600


class QueryRefus(ValueError):
    """Refus explicite (requête invalide, colonne disparue, trop de lignes…) : rien n'est remplacé."""


class QueryIndisponible(RuntimeError):
    """Query injoignable ou en panne : rien n'est remplacé."""


class QueryVerrouille(RuntimeError):
    """Donnée MANDATES sans jeton valide : le mot de passe est à saisir. Rien n'est remplacé."""
    code = "gsm_verrouille"

    def __init__(self):
        super().__init__("Données MANDATES : mot de passe demandé.")


JETON_GSM = re.compile(r"mandates\.\d{1,12}\.[0-9a-f]{64}")


@dataclass(frozen=True)
class Liaison:
    """Accès à Query pour UNE demande : adresse du service et jeton MANDATES de la personne. Le jeton n'est ni gardé, ni
    journalisé, ni affiché."""
    query_url: str
    jeton: str | None = field(default=None, repr=False)


def liaison(reglages, jeton) -> Liaison:
    return Liaison(reglages.query_url, jeton if isinstance(jeton, str) and JETON_GSM.fullmatch(jeton) else None)


def _protection(resultat: dict) -> str | None:
    return "mandates" if "mandates" in (resultat.get("protection") or []) else None


# ---------------------------------------------------------------------------------------------------------------------
# Contrat (même règle que contrats.js › validateQueryLink)
# ---------------------------------------------------------------------------------------------------------------------

def _texte(v, maxi: int, vide: bool = False) -> bool:
    return isinstance(v, str) and len(v) <= maxi and (vide or bool(v.strip())) and not any(ord(c) < 32 for c in v)


def _jour(v) -> bool:
    if not (isinstance(v, str) and JOUR.fullmatch(v)):
        return False
    try:
        date.fromisoformat(v)
        return True
    except ValueError:
        return False


def _scalaire(v) -> bool:
    return v is None or isinstance(v, (str, bool)) or (isinstance(v, (int, float)) and math.isfinite(v))


def erreur_params(p) -> str | None:
    if not (isinstance(p, dict) and set(p) == {"asOf", "fonds"}):
        return "params : { asOf, fonds } attendu."
    if not (p["asOf"] in ("presentation", "requete") or _jour(p["asOf"])):
        return "params.asOf : « presentation », « requete » ou date AAAA-MM-JJ attendu."
    f = p["fonds"]
    if not (f in ("presentation", "requete", "tous") or (isinstance(f, list) and 1 <= len(f) <= 20 and len(set(map(str, f))) == len(f)
                                                          and all(isinstance(c, str) and CODE_FONDS.fullmatch(c) for c in f))):
        return "params.fonds : « presentation », « requete », « tous » ou liste de codes de fonds attendu."
    return None


def erreurs_liaison_query(el: dict, err) -> None:
    x = el.get("queryLink")
    if not isinstance(x, dict) or set(x) - CLES or not OBLIGATOIRES <= set(x):
        err("objet { automationId, kind, source, definition, params, mapping, free, lastRefresh } attendu.")
        return
    if not (isinstance(x["automationId"], str) and ID_AUTOMATISATION.fullmatch(x["automationId"])):
        err("automationId invalide (aql-…).")
    genre = x["kind"]
    if genre not in GENRES or el.get("kind") != genre:
        err("kind : « table » ou « chart » attendu, identique au type de l'objet.")
        genre = el.get("kind")
        if genre not in GENRES:
            return
    s = x["source"]
    if not (isinstance(s, dict) and set(s) == {"type", "id", "name", "dossier", "revision"}):
        err("source : { type, id, name, dossier, revision } attendu.")
    else:
        if s["type"] != GENRES[genre]:
            err("source.type : « requete » pour un tableau, « graphique » pour un graphique.")
        if not (isinstance(s["id"], str) and ID_QUERY.fullmatch(s["id"])):
            err("source.id invalide.")
        if not _texte(s["name"], 200):
            err("source.name : texte de 1 à 200 caractères attendu.")
        if not _texte(s["dossier"], 200, vide=True):
            err("source.dossier : texte de 200 caractères au plus attendu.")
        if not (isinstance(s["revision"], str) and HEX64.fullmatch(s["revision"])):
            err("source.revision : empreinte sha256 attendue.")
    d = x["definition"]
    if genre == "table" and not (isinstance(d, dict) and isinstance(d.get("steps"), list) and d["steps"]):
        err("definition : requête Query { steps, … } attendue.")
    elif genre == "chart" and not _definition_graphique(d):
        err(f"definition : {{ viz, requetes }} attendu (graphique Visualize et copie de ses 1 à {REQUETES_MAX} requêtes).")
    elif len(json.dumps(d, ensure_ascii=False)) > DEFINITION_MAX:
        err(f"definition : {DEFINITION_MAX // 1024} Kio au plus.")
    probleme = erreur_params(x["params"])
    if probleme:
        err(probleme)
    c = el.get("content") or {}
    if genre == "chart":
        _erreurs_mapping_graphique(x, c, err)
    else:
        _erreurs_mapping_tableau(x, c, err)
    if "protection" in x and x["protection"] != "mandates":
        err("protection : « mandates » attendu.")
    if "bandes" in x:
        b = x["bandes"]
        if genre != "table":
            err("bandes : réservées aux tableaux.")
        elif not (isinstance(b, dict) and set(b) == {"paire", "impaire"}
                  and all(v is None or (isinstance(v, str) and HEXA.fullmatch(v)) for v in b.values())):
            err("bandes : { paire, impaire } attendu, couleurs #RRGGBB ou null.")
    lr = x.get("lastRefresh")
    if lr is not None and not (
            isinstance(lr, dict) and set(lr) == {"at", "requested", "served", "rows", "warnings", "status", "revision"}
            and _texte(lr["at"], 40) and (lr["requested"] is None or _jour(lr["requested"]))
            and isinstance(lr["served"], dict) and all(_texte(k, 40, vide=True) and _jour(v) for k, v in lr["served"].items())
            and isinstance(lr["rows"], int) and not isinstance(lr["rows"], bool) and lr["rows"] >= 0
            and isinstance(lr["warnings"], list) and len(lr["warnings"]) <= 20 and all(_texte(w, 500) for w in lr["warnings"])
            and lr["status"] in ("ok", "warning") and isinstance(lr["revision"], str) and HEX64.fullmatch(lr["revision"])):
        err("lastRefresh : { at, requested, served, rows, warnings, status, revision } ou null attendu.")
    if el.get("excelLink") is not None:
        err("un objet relié à Query ne peut pas être relié aussi à Excel (une seule source d'automatisation).")
    if any(isinstance(b, dict) and b.get("seriesId") is not None for b in el.get("bindings") or []):
        err("un objet relié à Query ne peut pas être relié aussi au DataLoader (une seule source d'automatisation).")


def _definition_graphique(d) -> bool:
    if not (isinstance(d, dict) and set(d) == {"viz", "requetes"} and isinstance(d["viz"], dict) and isinstance(d["requetes"], dict)):
        return False
    v, r = d["viz"], d["requetes"]
    return (isinstance(v.get("data"), dict) and isinstance(v["data"].get("query"), dict) and isinstance(v.get("chart"), dict)
            and v["chart"].get("type") in TYPES_VIZ and 1 <= len(r) <= REQUETES_MAX
            and all(isinstance(k, str) and k and isinstance(q, dict) and isinstance(q.get("steps"), list) and q["steps"] for k, q in r.items()))


def _paires(v, maxi: int) -> bool:
    return isinstance(v, list) and all(isinstance(e, list) and len(e) == 2 and _texte(e[0], maxi) and isinstance(e[1], str) for e in v)


def _erreurs_mapping_graphique(x: dict, c: dict, err) -> None:
    series = [s.get("seriesKey") for s in c.get("series") or [] if isinstance(s, dict)]
    parts = [p.get("sliceKey") for p in c.get("slices") or [] if isinstance(p, dict)]
    m = x["mapping"]
    if not (isinstance(m, dict) and set(m) == {"series", "slices"}):
        err("mapping : { series, slices } attendu pour un graphique.")
    else:
        for nom, cles, what in (("series", series, "seriesKey"), ("slices", parts, "sliceKey")):
            v = m[nom]
            if not _paires(v, 200):
                err(f"mapping.{nom} : liste de [nom Query, {what}] attendue.")
            elif (len({e[0] for e in v}) != len(v) or len({e[1] for e in v}) != len(v)
                  or sorted(e[1] for e in v) != sorted(k for k in cles if isinstance(k, str))):
                err(f"mapping.{nom} : une entrée par {what} du graphique, sans doublon.")
    if "free" in x:
        err("free : réservé aux tableaux.")


def _erreurs_mapping_tableau(x: dict, c: dict, err) -> None:
    colonnes = [col.get("columnKey") for col in c.get("columns") or [] if isinstance(col, dict)]
    lignes = [r.get("rowKey") for r in c.get("rows") or [] if isinstance(r, dict)]
    m = x["mapping"]
    mappees: list = []
    if not (isinstance(m, dict) and set(m) == {"columns", "key", "rows", "headerRow"}):
        err("mapping : { columns, key, rows, headerRow } attendu.")
    else:
        paires = m["columns"]
        if not (isinstance(paires, list) and 1 <= len(paires) <= COLONNES_MAX
                and all(isinstance(e, list) and len(e) == 2 and _texte(e[0], 120) and isinstance(e[1], str) for e in paires)):
            err(f"mapping.columns : 1 à {COLONNES_MAX} paires [colonne Query, clé TRAME] attendues.")
        else:
            mappees = [e[1] for e in paires]
            if len(set(mappees)) != len(mappees) or len({e[0] for e in paires}) != len(paires) or any(k not in colonnes for k in mappees):
                err("mapping.columns : colonne Query ou clé TRAME en double, ou clé TRAME inconnue.")
        k = m["key"]
        if not (isinstance(k, list) and 1 <= len(k) <= CLE_MAX and all(_texte(e, 120) for e in k) and len(set(k)) == len(k)):
            err(f"mapping.key : 1 à {CLE_MAX} colonnes Query attendues.")
        r = m["rows"]
        if not (isinstance(r, list) and all(isinstance(e, list) and len(e) == 2 and _texte(e[0], 400) and isinstance(e[1], str) for e in r)):
            err("mapping.rows : liste de [clé de ligne, rowKey] attendue.")
        else:
            cibles = [e[1] for e in r]
            if len(set(cibles)) != len(cibles) or len({e[0] for e in r}) != len(r) or any(rk not in lignes for rk in cibles):
                err("mapping.rows : clé de ligne ou rowKey en double, ou rowKey inconnue.")
            elif m["headerRow"] in cibles:
                err("mapping.headerRow : la ligne d'en-tête ne porte pas de clé.")
        if m["headerRow"] is not None and m["headerRow"] not in lignes:
            err("mapping.headerRow : ligne inconnue.")
    fr = x.get("free", {"columns": [], "orphans": []})
    if not (isinstance(fr, dict) and set(fr) == {"columns", "orphans"} and isinstance(fr["columns"], list)
            and all(isinstance(k, str) for k in fr["columns"]) and isinstance(fr["orphans"], list)):
        err("free : { columns, orphans } attendu.")
    else:
        if len(set(fr["columns"])) != len(fr["columns"]) or any(k not in colonnes or k in mappees for k in fr["columns"]):
            err("free.columns : clé TRAME inconnue, en double ou déjà reliée à une colonne Query.")
        elif mappees and set(mappees) | set(fr["columns"]) != set(colonnes):
            err("chaque colonne du tableau est soit reliée à Query (mapping.columns), soit libre (free.columns).")
        if len(fr["orphans"]) > ORPHELINES_MAX or not all(
                isinstance(o, dict) and set(o) == {"key", "label", "cells", "since"} and _texte(o["key"], 400)
                and _texte(o["label"], 200, vide=True) and _jour(o["since"]) and isinstance(o["cells"], dict)
                and all(isinstance(ck, str) and isinstance(cv, dict) and _scalaire(cv.get("value")) for ck, cv in o["cells"].items())
                for o in fr["orphans"]):
            err(f"free.orphans : {ORPHELINES_MAX} saisies au plus {{ key, label, cells, since }}.")


# ---------------------------------------------------------------------------------------------------------------------
# Client Query : banque, exécution en job, mémoire (une lecture par définition, une seule en vol)
# ---------------------------------------------------------------------------------------------------------------------

_MEMOIRE: dict[str, tuple[float, dict]] = {}
_EN_VOL: dict[str, threading.Event] = {}
_VERROU = threading.Lock()
_PLACES = threading.BoundedSemaphore(2)       # deux exécutions à la fois vers Query (son pool en compte 4)


def vider_memoire() -> None:
    with _VERROU:
        _MEMOIRE.clear()


def _client(reglages, delai: float = 30.0) -> httpx.Client:
    if not reglages.query_url:
        raise QueryIndisponible("Liaison avec Query coupée sur ce serveur (TRAME_QUERY_URL vide).")
    return httpx.Client(base_url=reglages.query_url, timeout=delai)


def _appel(reglages, methode: str, chemin: str, **kw):
    jeton = getattr(reglages, "jeton", None)
    try:
        with _client(reglages) as c:
            r = c.request(methode, chemin, headers={"X-MANDATES-Token": jeton} if jeton else None, **kw)
    except httpx.HTTPError as exc:
        raise QueryIndisponible(f"Query injoignable ({type(exc).__name__}).") from exc
    if r.status_code < 400:
        return r.json() if r.content else None
    try:
        corps = r.json()
    except ValueError:
        corps = {}
    detail = corps.get("detail") if isinstance(corps, dict) else None
    if r.status_code == 401 and isinstance(corps, dict) and corps.get("code") == QueryVerrouille.code:
        raise QueryVerrouille()
    if r.status_code == 503 and detail:                     # Query répond, une de ses sources non (MANDATES)
        raise QueryIndisponible(str(detail))
    if r.status_code >= 500:
        raise QueryIndisponible(f"Query en erreur ({r.status_code}).")
    raise QueryRefus(str(detail or r.text[:300] or f"refus de Query ({r.status_code})"))


def banque(reglages, espace: str = "requetes") -> dict:
    """Requêtes (ou graphiques Visualize, `espace` = « graphiques ») sauvegardés dans Query, par dossier, sans définition."""
    if espace == "graphiques":
        dossiers = _appel(reglages, "GET", "/api/dossiers", params={"espace": "graphiques"})
        graphiques = _appel(reglages, "GET", "/api/viz/saved")
        return {"dossiers": dossiers, "graphiques": [{k: g.get(k) for k in ("id", "name", "groupe", "description", "revision", "reference",
                                                                            "type", "updated_at", "protection")} for g in graphiques]}
    dossiers = _appel(reglages, "GET", "/api/dossiers", params={"espace": "requetes"})
    requetes = _appel(reglages, "GET", "/api/saved")
    return {"dossiers": dossiers, "requetes": [{k: q.get(k) for k in ("id", "name", "groupe", "description", "revision", "reference",
                                                                       "updated_at", "protection")} for q in requetes]}


def requete(reglages, requete_id: str) -> dict:
    if not ID_QUERY.fullmatch(requete_id or ""):
        raise QueryRefus("identifiant de requête invalide")
    return _appel(reglages, "GET", f"/api/saved/{requete_id}")


def revisions(reglages, ids: list[str], graphiques: list[str] | None = None) -> dict:
    return _appel(reglages, "POST", "/api/revisions", json={"requetes": ids, "graphiques": graphiques or []})


def graphique(reglages, graphique_id: str) -> dict:
    if not ID_QUERY.fullmatch(graphique_id or ""):
        raise QueryRefus("identifiant de graphique invalide")
    return _appel(reglages, "GET", f"/api/viz/saved/{graphique_id}")


def canonique(d) -> str:
    return json.dumps(d, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def empreinte(d) -> str:
    """Même calcul que Query (saved.revision) : sha256 du JSON canonique, sans le nom."""
    d = {k: v for k, v in d.items() if k != "name"} if isinstance(d, dict) else d
    return hashlib.sha256(canonique(d).encode("utf-8")).hexdigest()


def _duree_memoire(definition: dict) -> int:
    """Date passée fixée : 24 h (une pièce passée ne bouge plus) ; sinon 5 min (dernière disponible, date relative)."""
    a = definition.get("as_of")
    if _jour(a) and a < date.today().isoformat() and not definition.get("arretes"):
        return MEMOIRE_LONGUE
    return MEMOIRE_COURTE


def _executer_job(reglages, definition: dict, graphique: bool = False) -> dict:
    with _PLACES:
        job = _appel(reglages, "POST", "/api/viz/run" if graphique else "/api/run", json=definition)["job_id"]
        fin, attente = time.monotonic() + DELAI_JOB, 0.3
        while True:
            j = _appel(reglages, "GET", f"/api/jobs/{job}")
            if j["status"] not in ("queued", "running"):
                break
            if time.monotonic() > fin:
                raise QueryIndisponible(f"Query n'a pas répondu en {DELAI_JOB} s.")
            time.sleep(attente)
            attente = min(attente * 1.5, 2.0)
        if j["status"] == "error" and j.get("error_code") == QueryVerrouille.code:
            raise QueryVerrouille()
        if j["status"] == "error":
            raise QueryRefus(j.get("error") or "exécution en erreur dans Query")
        d = (_appel(reglages, "GET", f"/api/jobs/{job}/chart") if graphique
             else _appel(reglages, "GET", f"/api/jobs/{job}/data", params={"limit": 5000}))
        d["elapsed_s"] = j.get("elapsed_s")
        return d


def executer(reglages, definition: dict, forcer: bool = False) -> dict:
    """Exécute une définition (déjà paramétrée) ; résultat en mémoire, une seule lecture en vol par définition."""
    return _une_lecture("requete:" + empreinte(definition), _duree_memoire(definition),
                        lambda: _executer_job(reglages, definition), forcer)


def _une_lecture(cle: str, duree: int, lire, forcer: bool) -> dict:
    """Mémoire des résultats (niveau 2) et une seule lecture en vol par clé (niveau 3) ; un nouvel essai si Query a
    redémarré entre-temps (« Résultat expiré »). Un résultat MANDATES n'est jamais partagé : une demande qui attendait une
    lecture protégée refait la sienne, avec son propre jeton."""
    while True:
        with _VERROU:
            hit = _MEMOIRE.get(cle)
            if hit and not forcer and hit[0] > time.monotonic():
                return {**hit[1], "from_cache": True}
            evt = _EN_VOL.get(cle)
            if evt is None:
                evt = _EN_VOL[cle] = threading.Event()
                break
        evt.wait(DELAI_JOB + 10)
        forcer = False          # la lecture qu'on attendait vient d'arriver : elle suffit
    try:
        try:
            res = lire()
        except QueryRefus as exc:
            if "expiré" not in str(exc):
                raise
            res = lire()                                 # Query redémarré entre-temps : un seul nouvel essai
        if not _protection(res):              # un résultat MANDATES n'est jamais gardé : la lecture suivante refait son contrôle
            with _VERROU:
                _MEMOIRE[cle] = (time.monotonic() + duree, res)
        return {**res, "from_cache": False}
    finally:
        with _VERROU:
            _EN_VOL.pop(cle, None)
        evt.set()


# ---------------------------------------------------------------------------------------------------------------------
# Paramètres, formats, construction et actualisation du tableau
# ---------------------------------------------------------------------------------------------------------------------

def parametrer(definition: dict, params: dict, ancre: str, fonds_slide: str | None) -> tuple[dict, str | None]:
    """Copie de la définition avec les paramètres de l'objet ; rend aussi la date demandée (None = celle de la requête)."""
    d = copy.deepcopy(definition)
    a = params.get("asOf", "presentation")
    if a == "presentation":
        d["as_of"] = ancre
    elif _jour(a):
        d["as_of"] = a
    f = params.get("fonds", "requete")
    if f == "presentation":
        if not fonds_slide:
            raise QueryRefus("Cette slide n'a pas de fonds : choisissez le ou les fonds de l'objet.")
        d["fonds"] = [fonds_slide]
    elif f == "tous":
        d["fonds"] = "tous"
    elif isinstance(f, list):
        d["fonds"] = list(f)
    requested = d.get("as_of") if _jour(d.get("as_of")) else None
    return d, requested


_POURCENT = re.compile(r"(^|_)(poids|part|pct|perf|performance|rendement|variation)(_|$)")
_EUR = re.compile(r"(^|_)(valeur_eur|encours|montant_eur|actif_net|valeur|montant|valorisation|pmvl)(_|$)")


def format_defaut(nom: str, dtype: str, valeurs: list) -> dict:
    """Format Trame proposé pour une colonne Query. Les pourcentages de Query sont en POINTS (7,45 = 7,45 %) : format
    percent SANS percentBasis (défaut Trame = points), jamais « fraction »."""
    if dtype in ("float", "int"):
        if _POURCENT.search(nom):
            return {"kind": "percent", "decimals": 2, "currency": None}
        if _EUR.search(nom):
            return {"kind": "currency", "decimals": 0, "currency": "EUR"}
        return {"kind": "number", "decimals": 0 if dtype == "int" else 2, "currency": None}
    remplies = [v for v in valeurs if v not in (None, "")]
    if remplies and all(_jour(v) for v in remplies):
        return {"kind": "date", "decimals": 0, "currency": None}
    return {"kind": "text", "decimals": 0, "currency": None}


def _cle_ligne(ligne: dict, cle: list[str]) -> str:
    vals = [ligne.get(k) for k in cle]
    if any(v in (None, "") for v in vals):
        raise QueryRefus(f"clé vide sur une ligne du résultat ({' + '.join(cle)}) : choisir une autre clé")
    return " | ".join(str(v) for v in vals)


def _lignes_et_cles(resultat: dict, cle: list[str]) -> tuple[list[dict], list[str]]:
    noms = [c["name"] for c in resultat["columns"]]
    manquantes = [k for k in cle if k not in noms]
    if manquantes:
        raise QueryRefus(f"colonne de clé absente du résultat : {', '.join(manquantes)}")
    if resultat.get("truncated") or resultat.get("n_rows", 0) > LIGNES_MAX:
        raise QueryRefus(f"{resultat.get('n_rows')} lignes, {LIGNES_MAX} au plus sur une slide : filtrez ou limitez dans Query")
    lignes = [dict(zip(noms, r)) for r in resultat["rows"]]
    cles = [_cle_ligne(l, cle) for l in lignes]
    if len(set(cles)) != len(cles):
        doublon = next(k for k in cles if cles.count(k) > 1)
        raise QueryRefus(f"clé « {' + '.join(cle)} » répétée dans le résultat ({doublon}) : choisir une clé composée (ex. fonds + isin)")
    return lignes, cles


def _vides_du_total(lignes: list[dict], definition: dict) -> list[dict]:
    """Dernière ligne d'une requête finie par un bloc Total : colonnes non sommées vides à dessein (""), alors que null
    s'affiche « Non renseigné ». Les autres lignes gardent null : la valeur y manque vraiment."""
    etapes = definition.get("steps") or []
    if not lignes or not etapes or etapes[-1].get("type") != "total":
        return lignes
    return lignes[:-1] + [{k: "" if v is None else v for k, v in lignes[-1].items()}]


def _avertissements(resultat: dict, requested: str | None) -> tuple[dict, list[str], str]:
    """Dates servies par périmètre ; avertissements de Query ; statut. Un glissement de date dans la tolérance
    (week-end, férié) n'est PAS un avertissement : Query le signale (statut partial), Trame le garde en vert."""
    servies: dict[str, str] = {}
    provenance = []
    for p in resultat.get("provenance") or []:                 # graphique : provenance groupée par requête
        provenance.extend(p.get("items") or [] if isinstance(p, dict) and "items" in p else [p])
    for p in provenance:
        if _jour(p.get("served_date")):
            servies[p.get("scope") or ""] = p["served_date"]
    retard = []
    if requested:
        for scope, s in servies.items():
            ecart = (date.fromisoformat(requested) - date.fromisoformat(s)).days
            if ecart > TOLERANCE_JOURS:
                retard.append(f"{scope or 'résultat'} servi au {s[8:10]}/{s[5:7]}/{s[:4]}")
    glissement = re.compile(r"demandé \d{4}-\d{2}-\d{2}, servi|dates servies différentes")
    autres = list(dict.fromkeys(w for w in resultat.get("warnings") or [] if not glissement.search(w)))   # Query peut répéter un avertissement
    avert = [f"Date en retard : {', '.join(retard)}"] if retard else []
    avert += [w[:500] for w in autres]
    return servies, avert[:20], "warning" if avert else "ok"


def _maintenant() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _nouvel_id(prefixe: str) -> str:
    return f"{prefixe}-{secrets.token_hex(6)}"


TAILLE = 11
MARINE, BORDURE, FOND_ENTETE = "#002060", "#DFE4EA", "#F2F2F2"


def _largeur(fmt: dict, entete: str, valeurs: list) -> float:
    """Part de largeur d'une colonne d'après son contenu (en-tête et valeurs affichées) : une date tient sur une ligne,
    un texte long prend la place qu'il lui faut sans écraser les nombres."""
    if fmt["kind"] == "date":
        n = 10
    elif fmt["kind"] == "text":
        n = max([len(str(v)) for v in valeurs if v is not None] or [0])
    else:
        n = max([len(f"{abs(v):,.{fmt.get('decimals') or 0}f}") + 2 for v in valeurs if isinstance(v, (int, float))] or [0])
    n = max(n, len(entete) * 1.1)
    return round(min(3.2, max(0.6, n / 9)), 2)


def construire(saved: dict, params: dict, colonnes: list[dict], cle: list[str], libres: list[str], resultat: dict,
               requested: str | None, definition: dict) -> dict:
    """Nouvel élément tableau relié à Query. `colonnes` = [{col, header, format?}] dans l'ordre ; `libres` = en-têtes des
    colonnes libres ajoutées à droite."""
    if not colonnes or len(colonnes) + len(libres) > COLONNES_MAX:
        raise QueryRefus(f"1 à {COLONNES_MAX} colonnes au total")
    if not 1 <= len(cle) <= CLE_MAX:
        raise QueryRefus("clé : une à trois colonnes")
    noms = {c["name"]: c["dtype"] for c in resultat["columns"]}
    absentes = [c["col"] for c in colonnes if c["col"] not in noms]
    if absentes:
        raise QueryRefus(f"colonnes absentes du résultat : {', '.join(absentes)}")
    if len({c["col"] for c in colonnes}) != len(colonnes):
        raise QueryRefus("une colonne Query choisie deux fois")
    lignes, cles = _lignes_et_cles(resultat, cle)
    entetes = [(c.get("header") or c["col"]).strip()[:120] or c["col"] for c in colonnes] + [(h or "").strip()[:120] or "Commentaire" for h in libres]
    ck = [f"c{i + 1}" for i in range(len(entetes))]
    mappees, libres_k = ck[:len(colonnes)], ck[len(colonnes):]
    formats = []
    for c in colonnes:
        f = c.get("format")
        formats.append(f if isinstance(f, dict) else format_defaut(c["col"], noms[c["col"]], [l.get(c["col"]) for l in lignes]))
    formats += [{"kind": "text", "decimals": 0, "currency": None}] * len(libres)
    rows = [{"rowKey": "r0", "cells": {k: {"value": h, "bindingId": None} for k, h in zip(ck, entetes)}}]
    rows_map = []
    for l, k in zip(_vides_du_total(lignes, definition), cles):
        rk = _nouvel_id("rq")
        cells = {kk: {"value": l.get(c["col"]), "bindingId": None} for kk, c in zip(mappees, colonnes)}
        cells.update({kk: {"value": "", "bindingId": None} for kk in libres_k})
        rows.append({"rowKey": rk, "cells": cells})
        rows_map.append([k, rk])
    largeurs = [_largeur(f, h, [l.get(c["col"]) for l in lignes]) for f, h, c in zip(formats, entetes, colonnes)] + [2.0] * len(libres)
    style = {"fontFamily": "Calibri", "fontSizePt": TAILLE, "bodyBackground": "#FFFFFF", "bodyColor": MARINE,
             "borderColor": BORDURE, "border": {"widthPt": 0.75, "dash": "solid", "inner": "horizontal", "outer": True},
             "zebra": False, "showHeader": False,
             "columnStyles": {k: {"align": "left" if f["kind"] == "text" else "right", "widthRatio": w, "format": f}
                              for k, f, w in zip(ck, formats, largeurs)},
             "rowStyles": {"r0": {"background": FOND_ENTETE, "color": MARINE, "bold": True, "heightPt": round(TAILLE * 1.2 + 4.75, 2)}},
             "cellStyles": {"r0": {k: {"format": {"kind": "text", "decimals": 0, "currency": None},
                                       "align": "left" if f["kind"] == "text" else "right"} for k, f in zip(ck, formats)}}}
    servies, avert, statut = _avertissements(resultat, requested)
    lien = {"automationId": _nouvel_id("aql"), "kind": "table",
            "source": {"type": "requete", "id": saved["id"], "name": saved["name"][:200], "dossier": (saved.get("groupe") or "")[:200],
                       "revision": empreinte(saved["query"])},
            "definition": saved["query"], "params": params,
            "mapping": {"columns": [[c["col"], k] for c, k in zip(colonnes, mappees)], "key": list(cle), "rows": rows_map, "headerRow": "r0"},
            "free": {"columns": libres_k, "orphans": []},
            "lastRefresh": {"at": _maintenant(), "requested": requested, "served": servies, "rows": len(lignes), "warnings": avert,
                            "status": statut, "revision": empreinte(saved["query"])}}
    _noter_protection(lien, resultat)
    hauteur = min(0.7, 0.06 * (len(lignes) + 1) + 0.02)
    return {"elementId": _nouvel_id("el"), "kind": "table", "name": saved["name"][:120],
            "description": f"Source : Query, requête « {saved['name']} »" + (f" (dossier {saved['groupe']})" if saved.get("groupe") else "") + ".",
            "layout": {"x": 0.05, "y": 0.2, "width": 0.9, "height": round(hauteur, 4), "rotation": 0.0}, "locked": False,
            "detection": {"detected": True, "origin": "user-inserted"}, "bindings": [],
            "content": {"columns": [{"columnKey": k, "header": h} for k, h in zip(ck, entetes)], "rows": rows},
            "style": style, "queryLink": lien}


def _vide(cellule: dict) -> bool:
    return not isinstance(cellule, dict) or (cellule.get("value") in (None, "") and not cellule.get("formula"))


def _noter_protection(lien: dict, resultat: dict) -> None:
    """`protection` dit d'où viennent les valeurs affichées : posée ou retirée à chaque lecture."""
    if _protection(resultat):
        lien["protection"] = "mandates"
    else:
        lien.pop("protection", None)


def poser_bandes(el: dict) -> None:
    """Fonds des lignes par RANG (la première sous l'en-tête est impaire). Les styles de Trame suivent la ligne, donc le
    titre : sans cette reprise, un changement d'ordre mélange l'alternance. Même règle que query-automation.js › poserBandes."""
    bandes = el["queryLink"].get("bandes")
    if not bandes:
        return
    styles = el.setdefault("style", {}).setdefault("rowStyles", {})
    entete = el["queryLink"]["mapping"]["headerRow"]
    lignes = [r["rowKey"] for r in el["content"]["rows"] if r["rowKey"] != entete]
    for rang, rk in enumerate(lignes, start=1):
        couleur = bandes["impaire" if rang % 2 else "paire"]
        st = styles.setdefault(rk, {})
        if couleur:
            st["background"] = couleur
        else:
            st.pop("background", None)
        if not st:
            del styles[rk]


def actualiser_element(el: dict, resultat: dict, requested: str | None, definition_source: dict | None = None,
                       source: dict | None = None, aujourd_hui: str | None = None) -> dict:
    """Nouvelle version de l'élément après une lecture de Query. Mise en forme gardée ; valeurs des colonnes reliées
    remplacées ; lignes reconstruites dans l'ordre du résultat, chaque ligne gardant son rowKey (et donc ses styles et ses
    cellules libres) tant que sa clé reste ; saisies libres des lignes sorties gardées en orphelines, rendues si la clé
    revient. `definition_source` + `source` : reprise de la nouvelle version de Query."""
    nouveau = copy.deepcopy(el)
    lien = nouveau["queryLink"]
    m, fr = lien["mapping"], lien.setdefault("free", {"columns": [], "orphans": []})
    noms = [c["name"] for c in resultat["columns"]]
    absentes = [q for q, _ in m["columns"] if q not in noms]
    if absentes:
        raise QueryRefus(f"colonne disparue du résultat Query : {', '.join(absentes)} (dernières valeurs gardées)")
    lignes, cles = _lignes_et_cles(resultat, m["key"])
    contenu = nouveau["content"]
    entete = next((r for r in contenu["rows"] if r["rowKey"] == m["headerRow"]), None)
    par_rk = {r["rowKey"]: r for r in contenu["rows"]}
    rk_de = {k: rk for k, rk in m["rows"]}
    libres_k = fr["columns"]
    q_de = dict((k, q) for q, k in m["columns"])
    colonnes = [c["columnKey"] for c in contenu["columns"]]
    orphelines = {o["key"]: o for o in fr["orphans"]}
    jour = aujourd_hui or date.today().isoformat()
    rows, rows_map, gardees = ([entete] if entete else []), [], set()
    for l, k in zip(_vides_du_total(lignes, definition_source or lien["definition"]), cles):
        rk = rk_de.get(k)
        ancienne = par_rk.get(rk) if rk else None
        if ancienne is None:
            rk = _nouvel_id("rq")
            cells = {kk: {"value": "", "bindingId": None} for kk in libres_k}
            o = orphelines.pop(k, None)
            if o:                                                  # la clé revient : sa saisie aussi
                for kk, cv in o["cells"].items():
                    if kk in libres_k:
                        cells[kk] = copy.deepcopy(cv)
        else:
            gardees.add(rk)
            cells = {kk: copy.deepcopy(ancienne["cells"].get(kk, {"value": "", "bindingId": None})) for kk in libres_k}
        for kk in colonnes:
            if kk in q_de:
                cells[kk] = {"value": l.get(q_de[kk]), "bindingId": None}
        rows.append({"rowKey": rk, "cells": {kk: cells[kk] for kk in colonnes}})
        rows_map.append([k, rk])
    for k, rk in m["rows"]:                                        # lignes sorties : leurs saisies libres deviennent orphelines
        if rk in gardees or rk not in par_rk:
            continue
        r = par_rk[rk]
        saisies = {kk: copy.deepcopy(r["cells"][kk]) for kk in libres_k if kk in r["cells"] and not _vide(r["cells"][kk])}
        if saisies:
            # libellé lisible : première valeur TEXTE des colonnes reliées (le titre, pas le rang), sinon la clé
            label = next((r["cells"][kk].get("value") for kk in colonnes if kk in q_de and isinstance(r["cells"].get(kk, {}).get("value"), str)
                          and r["cells"][kk]["value"].strip()), k)
            orphelines[k] = {"key": k, "label": str(label)[:200], "cells": saisies, "since": jour}
    retirees = set(par_rk) - {r["rowKey"] for r in rows}
    st = nouveau.setdefault("style", {})
    for cle_style in ("rowStyles", "cellStyles"):
        if isinstance(st.get(cle_style), dict):
            for rk in retirees:
                st[cle_style].pop(rk, None)
    contenu["rows"] = rows
    if isinstance(contenu.get("merges"), list):                    # une fusion sur une ligne retirée n'a plus de sens
        contenu["merges"] = [f for f in contenu["merges"] if f.get("rowKey") not in retirees]
    m["rows"] = rows_map
    fr["orphans"] = list(orphelines.values())[-ORPHELINES_MAX:]
    if definition_source is not None and source is not None:
        lien["definition"], lien["source"] = definition_source, source
    servies, avert, statut = _avertissements(resultat, requested)
    lien["lastRefresh"] = {"at": _maintenant(), "requested": requested, "served": servies, "rows": len(lignes),
                           "warnings": avert, "status": statut, "revision": empreinte(lien["definition"])}
    _noter_protection(lien, resultat)
    poser_bandes(nouveau)
    return nouveau


# ---------------------------------------------------------------------------------------------------------------------
# Parcours appelés par les routes
# ---------------------------------------------------------------------------------------------------------------------

def _ancre(contexte: dict) -> str:
    from . import regles_dates
    return regles_dates.ancre_projet({"pitAnchor": contexte.get("pitAnchor")})


def _fonds_slide(contexte: dict) -> str | None:
    f = contexte.get("fondsSlide")
    return f if isinstance(f, str) and CODE_FONDS.fullmatch(f) else None


def valider_params(params) -> dict:
    p = {"asOf": "presentation", "fonds": "requete", **(params if isinstance(params, dict) else {})}
    p = {"asOf": p["asOf"], "fonds": p["fonds"]}
    probleme = erreur_params(p)
    if probleme:
        raise QueryRefus(probleme)
    return p


def apercu(reglages, requete_id: str, params, contexte: dict, forcer: bool = False) -> dict:
    saved = requete(reglages, requete_id)
    p = valider_params(params)
    definition, requested = parametrer(saved["query"], p, _ancre(contexte), _fonds_slide(contexte))
    res = executer(reglages, definition, forcer)
    lignes = [dict(zip([c["name"] for c in res["columns"]], r)) for r in res["rows"]]
    colonnes = [{**c, "format": format_defaut(c["name"], c["dtype"], [l.get(c["name"]) for l in lignes])} for c in res["columns"]]
    servies, avert, statut = _avertissements(res, requested)
    return {"requete": {k: saved.get(k) for k in ("id", "name", "groupe", "description", "revision", "reference")},
            "params": p, "requested": requested, "served": servies, "warnings": avert, "status": statut, "protection": _protection(res),
            "columns": colonnes, "rows": res["rows"][:LIGNES_MAX], "n_rows": res["n_rows"], "truncated": res.get("truncated", False),
            "lignesMax": LIGNES_MAX, "fromCache": res.get("from_cache", False), "elapsed": res.get("elapsed_s")}


def nouveau_tableau(reglages, corps: dict) -> dict:
    saved = requete(reglages, str(corps.get("requeteId") or ""))
    p = valider_params(corps.get("params"))
    contexte = corps.get("contexte") or {}
    definition, requested = parametrer(saved["query"], p, _ancre(contexte), _fonds_slide(contexte))
    res = executer(reglages, definition)
    colonnes = [c for c in corps.get("colonnes") or [] if isinstance(c, dict) and isinstance(c.get("col"), str)]
    cle = [k for k in corps.get("cle") or [] if isinstance(k, str)]
    libres = [h for h in corps.get("libres") or [] if isinstance(h, str)]
    el = construire(saved, p, colonnes, cle, libres, res, requested, definition)
    erreurs: list[str] = []
    erreurs_liaison_query(el, erreurs.append)
    if erreurs:
        raise QueryRefus("; ".join(erreurs))
    return el


def actualiser(reglages, el: dict, contexte: dict, reprendre: bool = False, forcer: bool = False) -> dict:
    if not isinstance(el, dict) or not isinstance(el.get("queryLink"), dict):
        raise QueryRefus("objet non relié à Query")
    erreurs: list[str] = []
    erreurs_liaison_query(el, erreurs.append)
    if erreurs:
        raise QueryRefus("; ".join(erreurs))
    lien = el["queryLink"]
    if lien["kind"] == "chart":
        return actualiser_graphique(reglages, el, contexte, reprendre, forcer)
    definition_source = source = None
    base = lien["definition"]
    if reprendre:
        saved = requete(reglages, lien["source"]["id"])
        base = definition_source = saved["query"]
        source = {"type": "requete", "id": saved["id"], "name": saved["name"][:200], "dossier": (saved.get("groupe") or "")[:200],
                  "revision": empreinte(saved["query"])}
    definition, requested = parametrer(base, lien["params"], _ancre(contexte), _fonds_slide(contexte))
    res = executer(reglages, definition, forcer)
    nouveau = actualiser_element(el, res, requested, definition_source, source)
    erreurs = []
    erreurs_liaison_query(nouveau, erreurs.append)
    if erreurs:
        raise QueryRefus("; ".join(erreurs))
    return {"element": nouveau, "fromCache": res.get("from_cache", False)}


def etat_versions(reglages, ids: list[str], graphiques: list[str] | None = None) -> dict:
    """Révision actuelle dans Query de chaque requête (None = disparue) : sert au « nouvelle version disponible ».
    Avec `graphiques` : {requetes: {…}, graphiques: {…}} ; sans (appel du lot 1) : les requêtes seules."""
    propres = lambda v: [i for i in dict.fromkeys(v or []) if isinstance(i, str) and ID_QUERY.fullmatch(i)][:500]
    ids, gids = propres(ids), propres(graphiques)
    if graphiques is None:
        return revisions(reglages, ids)["requetes"] if ids else {}
    return revisions(reglages, ids, gids) if ids or gids else {"requetes": {}, "graphiques": {}}


# ---------------------------------------------------------------------------------------------------------------------
# Lot 2 (10/12/2026) : graphiques Visualize de Query → graphiques Trame natifs (conversion : trame/query_graphiques.py)
# ---------------------------------------------------------------------------------------------------------------------

def _refs(viz: dict) -> list[dict]:
    data = viz.get("data") or {}
    return [data.get("query") or {}] + [(j or {}).get("query") or {} for j in data.get("joins") or []]


def _cle_ref(ref: dict) -> str:
    return ref.get("id") or ref.get("name") or ""


def definition_graphique(reglages, saved: dict) -> dict:
    """Copie figée d'un graphique Visualize : le graphique ET la définition de chacune de ses requêtes (un graphique
    désigne ses requêtes par identifiant : sans cette copie, modifier la requête changerait l'objet Trame)."""
    viz = copy.deepcopy(saved["viz"])
    requetes: dict = {}
    liste = None
    for ref in _refs(viz):
        cle = _cle_ref(ref)
        if not cle or cle in requetes:
            continue
        try:
            rec = requete(reglages, ref["id"]) if ref.get("id") else None
        except QueryRefus:
            rec = None
        if rec is None and ref.get("name"):
            liste = liste if liste is not None else _appel(reglages, "GET", "/api/saved")
            hit = next((q for q in liste if q.get("name") == ref["name"]), None)
            rec = requete(reglages, hit["id"]) if hit else None
        if rec is None:
            raise QueryRefus(f"la requête « {ref.get('name') or cle} » du graphique n'existe plus dans Query")
        requetes[cle] = rec["query"]
    return {"viz": viz, "requetes": requetes}


def empreinte_graphique(definition: dict) -> str:
    """Même calcul que Query (viz/store.py › chart_revision) : le graphique sans son nom, puis chacune de ses requêtes."""
    viz, req = definition["viz"], definition["requetes"]
    parts = [empreinte(viz)] + [empreinte(req[_cle_ref(r)]) if _cle_ref(r) in req else "absente:" + _cle_ref(r) for r in _refs(viz)]
    return empreinte({"parts": parts})


def parametrer_graphique(definition: dict, params: dict, ancre: str, fonds_slide: str | None) -> tuple[dict, str | None]:
    """Corps de POST /api/viz/run : le graphique figé, ses requêtes en ligne et les surcharges Fonds et Date de l'objet."""
    over: dict = {}
    a = params.get("asOf", "presentation")
    if a == "presentation":
        over["as_of"] = ancre
    elif _jour(a):
        over["as_of"] = a
    f = params.get("fonds", "requete")
    if f == "presentation":
        if not fonds_slide:
            raise QueryRefus("Cette slide n'a pas de fonds : choisissez le ou les fonds de l'objet.")
        over["fonds"] = [fonds_slide]
    elif f == "tous":
        over["fonds"] = "tous"
    elif isinstance(f, list):
        over["fonds"] = list(f)
    corps = {**copy.deepcopy(definition["viz"]), "inline": copy.deepcopy(definition["requetes"])}
    if over:
        corps["overrides"] = over
    requested = over.get("as_of") if _jour(over.get("as_of")) else None
    return corps, requested


def executer_graphique(reglages, corps: dict, forcer: bool = False) -> dict:
    a = (corps.get("overrides") or {}).get("as_of")
    duree = MEMOIRE_LONGUE if _jour(a) and a < date.today().isoformat() else MEMOIRE_COURTE
    return _une_lecture("graphique:" + empreinte(corps), duree, lambda: _executer_job(reglages, corps, graphique=True), forcer)


def _source_graphique(saved: dict) -> dict:
    """Révision donnée par Query (celle que POST /api/revisions comparera), jamais recalculée ici."""
    if not (isinstance(saved.get("revision"), str) and HEX64.fullmatch(saved["revision"])):
        raise QueryIndisponible("Query ne donne pas la révision de ce graphique : mettez Query à jour.")
    return {"type": "graphique", "id": saved["id"], "name": saved["name"][:200], "dossier": (saved.get("groupe") or "")[:200],
            "revision": saved["revision"]}


def _lire_graphique(reglages, graphique_id: str, params, contexte: dict, forcer: bool = False):
    from . import query_graphiques as qg
    saved = graphique(reglages, graphique_id)
    if not saved.get("type"):
        raise QueryRefus("Ce graphique Query n'a pas encore de type de graphique : terminez-le dans Visualize.")
    p = valider_params(params)
    definition = definition_graphique(reglages, saved)
    corps, requested = parametrer_graphique(definition, p, _ancre(contexte), _fonds_slide(contexte))
    res = executer_graphique(reglages, corps, forcer)
    return saved, p, definition, requested, res, qg


def apercu_graphique(reglages, graphique_id: str, params, contexte: dict, forcer: bool = False) -> dict:
    """Aperçu d'un graphique Visualize : sa conversion en graphique Trame (élément non inséré, pour le dessiner), ou la
    raison du refus."""
    saved, p, definition, requested, res, qg = _lire_graphique(reglages, graphique_id, params, contexte, forcer)
    servies, avert, statut = _avertissements(res, requested)
    sortie = {"graphique": {k: saved.get(k) for k in ("id", "name", "groupe", "description", "revision", "reference", "type")},
              "params": p, "requested": requested, "served": servies, "warnings": avert, "status": statut, "protection": _protection(res),
              "fromCache": res.get("from_cache", False), "elapsed": res.get("elapsed_s"), "refus": None, "notes": [], "element": None}
    try:
        sortie["element"] = construire_graphique(saved, p, definition, res, requested)
        sortie["notes"] = sortie["element"].pop("_notes", [])
    except qg.RefusGraphique as exc:
        sortie["refus"] = str(exc)
    return sortie


def construire_graphique(saved: dict, params: dict, definition: dict, res: dict, requested: str | None) -> dict:
    from . import query_graphiques as qg
    g = qg.convertir(res["chart"])
    content, style, mapping = qg.construire(g, None)
    servies, avert, statut = _avertissements(res, requested)
    lien = {"automationId": _nouvel_id("aql"), "kind": "chart", "source": _source_graphique(saved),
            "definition": definition, "params": params, "mapping": mapping,
            "lastRefresh": {"at": _maintenant(), "requested": requested, "served": servies, "rows": g["rows"], "warnings": avert,
                            "status": statut, "revision": empreinte_graphique(definition)}}
    _noter_protection(lien, res)
    camembert = content["chartType"] in ("pie", "doughnut")
    el = {"elementId": _nouvel_id("el"), "kind": "chart", "name": saved["name"][:120],
          "description": f"Source : Query, graphique « {saved['name']} »" + (f" (dossier {saved['groupe']})" if saved.get("groupe") else "") + ".",
          "layout": {"x": 0.2 if camembert else 0.08, "y": 0.2, "width": 0.6 if camembert else 0.84, "height": 0.66, "rotation": 0.0},
          "locked": False, "detection": {"detected": True, "origin": "user-inserted"}, "bindings": [],
          "content": content, "style": style, "queryLink": lien, "_notes": g["notes"]}
    return el


def nouveau_graphique(reglages, corps: dict) -> dict:
    from . import query_graphiques as qg
    saved, p, definition, requested, res, _ = _lire_graphique(reglages, str(corps.get("graphiqueId") or ""), corps.get("params"),
                                                              corps.get("contexte") or {})
    try:
        el = construire_graphique(saved, p, definition, res, requested)
    except qg.RefusGraphique as exc:
        raise QueryRefus(str(exc)) from None
    el.pop("_notes", None)
    erreurs: list[str] = []
    erreurs_liaison_query(el, erreurs.append)
    if erreurs:
        raise QueryRefus("; ".join(erreurs))
    return el


def actualiser_graphique(reglages, el: dict, contexte: dict, reprendre: bool = False, forcer: bool = False) -> dict:
    """Nouvelle lecture de la copie figée (ou, avec `reprendre`, du graphique tel qu'il est maintenant dans Query).
    Séries et parts remplacées, suivies par leur nom ; mise en forme gardée. Refus : rien n'est remplacé."""
    from . import query_graphiques as qg
    lien = el["queryLink"]
    definition, source = lien["definition"], lien["source"]
    change = False
    if reprendre:
        saved = graphique(reglages, lien["source"]["id"])
        definition = definition_graphique(reglages, saved)
        source = _source_graphique(saved)
        change = canonique(definition["viz"].get("chart")) != canonique(lien["definition"]["viz"].get("chart"))
    corps, requested = parametrer_graphique(definition, lien["params"], _ancre(contexte), _fonds_slide(contexte))
    res = executer_graphique(reglages, corps, forcer)
    try:
        g = qg.convertir(res["chart"])
    except qg.RefusGraphique as exc:
        raise QueryRefus(f"{exc} (dernières valeurs gardées)") from None
    nouveau = copy.deepcopy(el)
    content, style, mapping = qg.fusionner(el, g, change)
    servies, avert, statut = _avertissements(res, requested)
    nouveau["content"], nouveau["style"] = content, style
    lien = nouveau["queryLink"]
    lien["mapping"], lien["definition"], lien["source"] = mapping, definition, source
    lien["lastRefresh"] = {"at": _maintenant(), "requested": requested, "served": servies, "rows": g["rows"], "warnings": avert,
                           "status": statut, "revision": empreinte_graphique(definition)}
    _noter_protection(lien, res)
    erreurs: list[str] = []
    erreurs_liaison_query(nouveau, erreurs.append)
    if erreurs:
        raise QueryRefus("; ".join(erreurs))
    return {"element": nouveau, "fromCache": res.get("from_cache", False), "notes": g["notes"]}
