"""Projets de l'atelier : un fichier JSON par projet, au schéma « Project » du POC Deck Maker.

Le schéma est celui de `static/js/atelier/contrats.js` (identifiants, slides, éléments,
liaisons). Les champs propres à Trame vivent sous la clé `trame` : mainteneur, suppléant,
dernier auteur, dépôt d'origine. Les images incrustées (`data:`) sont sorties du JSON à
l'enregistrement et rangées par empreinte dans `data/images/`.

Schéma `poc-2` (contrat commun v1.1, module `poc2`) : un projet `poc-1` est migré **à la lecture** (projets et
modèles) ; le fichier n'est réécrit qu'au prochain enregistrement. Les valeurs corrigées par la migration sont
journalisées (contrat § 10.3).
"""
from __future__ import annotations

import base64
import binascii
import copy
import hashlib
import logging
import math
import os
import re
import secrets
from datetime import datetime, timezone
from pathlib import Path

from config import Settings

from . import fichiers, poc2, structure

SCHEMA = poc2.VERSION
SOURCES = ("blank", "import", "template")
GENRES = ("chart", "table", "text", "shape", "image")
ROLES = ("series", "cell")
MAX_SERIES = 5
DIAPO = {"aspectRatio": "16:9", "widthPt": 960, "heightPt": 540}
EPS = 1e-6
ETENDUE = 20   # P12-17 : espace de travail ±20 slides (contrats.js LIMITS.layoutSpan) ; hors slide permis, aberrant refusé

# Toujours contrôlés par fullmatch : avec re.match, « $ » accepterait un « \n » final.
ID_PROJET = re.compile(r"prj-[A-Za-z0-9_-]{1,64}")
ID_MODELE = re.compile(r"tpl-[A-Za-z0-9_-]{1,64}")
NOM_IMAGE = re.compile(r"[0-9a-f]{24}\.(png|jpg|gif|webp|svg)")
_DATA_URI = re.compile(r"^data:image/(png|jpeg|jpg|gif|webp|svg\+xml);base64,(.+)$", re.S)
_EXTENSIONS = {"png": "png", "jpeg": "jpg", "jpg": "jpg", "gif": "gif", "webp": "webp", "svg+xml": "svg"}
TYPES_IMAGE = {"png": "image/png", "jpg": "image/jpeg", "gif": "image/gif", "webp": "image/webp", "svg": "image/svg+xml"}

_journal = logging.getLogger("trame.projets")


class ProjetInvalide(ValueError):
    pass


class Conflit(Exception):
    """Le projet a été enregistré par quelqu'un d'autre depuis son ouverture."""


class ConflitRevision(Conflit):
    """P10.5-02 : révision attendue (`base`) différente de la révision actuelle ; `revision` = révision actuelle."""
    def __init__(self, message: str, revision: int):
        super().__init__(message)
        self.revision = revision


def maintenant() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def nouvel_id(prefixe: str) -> str:
    return f"{prefixe}-{secrets.token_hex(6)}"


def auteur_ref(nom: str | None) -> dict | None:
    nom = " ".join(str(nom or "").split())[:80]
    return {"userId": None, "displayName": nom} if nom else None


def _ecrire(chemin: Path, contenu) -> None:
    fichiers.ecrire_json(chemin, contenu, separators=(",", ":"))   # TASK 18 : atomique, temporaire unique, reprises


def _lire(chemin: Path, defaut):
    return fichiers.lire_json(chemin, defaut)


def _verrou(reglages: Settings):
    """TASK 18 : section exclusive du dossier de données (fils et processus), pour les lectures ET les écritures."""
    return fichiers.verrou(reglages.data_dir)


def _occupe(message: str):
    """`FichierOccupe` au message fidèle à ce qui s'est (ou non) passé ; l'API la renvoie en HTTP 503."""
    def relancer(exc: fichiers.FichierOccupe):
        raise fichiers.FichierOccupe(exc.errno, f"{message} ({exc.strerror}).") from exc
    return relancer


def _migre(projet) -> dict:
    """Copie `poc-2` du projet (migration § 10 si `poc-1`) ; les valeurs remplacées ou normalisées sont journalisées."""
    try:
        migre, rapport = poc2.migrer(projet)
    except poc2.MigrationRefusee as exc:
        ident = projet.get("projectId") if isinstance(projet, dict) else None
        raise ProjetInvalide(f"Projet {ident} illisible, migration poc-2 refusée : {exc}") from exc
    for c in rapport["changes"]:
        if c["action"] in ("replaced", "normalized"):
            _journal.warning("Migration poc-2 de %s : %s/%s %s %s : %r -> %r (%s)", migre.get("projectId"),
                             c["slideId"], c["elementId"], c["path"], c["action"], c["before"], c["after"], c["reason"])
    if rapport["changes"]:
        _journal.info("Migration %s -> %s de %s : %d changement(s).", rapport["from"], rapport["to"],
                      migre.get("projectId"), len(rapport["changes"]))
    return migre


def _chemin(reglages: Settings, projet_id: str) -> Path | None:
    return reglages.projets / f"{projet_id}.json" if ID_PROJET.fullmatch(projet_id or "") else None


# -- images ---------------------------------------------------------------------------

def sauver_image(reglages: Settings, contenu: bytes, extension: str) -> str:
    """Range une image par empreinte (une seule copie quel que soit le nombre de projets) ; renvoie son adresse."""
    nom = f"{hashlib.sha256(contenu).hexdigest()[:24]}.{extension}"
    chemin = reglages.images / nom
    if not chemin.exists():
        fichiers.ecrire_octets(chemin, contenu)   # TASK 18 : temporaire unique (deux dépôts de la même image)
    return f"api/images/{nom}"


def chemin_image(reglages: Settings, nom: str) -> Path | None:
    chemin = reglages.images / nom
    return chemin if NOM_IMAGE.fullmatch(nom) and chemin.exists() else None


def _sortir_images(reglages: Settings, projet: dict) -> None:
    # contrat v1.4 : le décor des dispositions est aussi un porteur d'images
    dispositions = projet.get("layouts") if isinstance(projet.get("layouts"), list) else []
    porteurs = list(projet["slides"]) + [{"elements": [e for e in d["decor"] if isinstance(e, dict)]} for d in dispositions
                                         if isinstance(d, dict) and isinstance(d.get("decor"), list)]
    for diapo in porteurs:
        for el in diapo["elements"]:
            src = (el.get("content") or {}).get("src") if el.get("kind") == "image" else None
            trouve = _DATA_URI.match(src) if isinstance(src, str) else None
            if not trouve:
                continue
            try:
                contenu = base64.b64decode(trouve.group(2), validate=False)
            except (binascii.Error, ValueError) as exc:
                raise ProjetInvalide(f"Image illisible dans l'élément {el.get('elementId')}.") from exc
            el["content"]["src"] = sauver_image(reglages, contenu, _EXTENSIONS[trouve.group(1)])


# -- validation (invariants du § 5.13 de UI_CONTRACTS.md) -----------------------------

def _compter_refs(noeud, refs: dict) -> None:
    if isinstance(noeud, list):
        for n in noeud:
            _compter_refs(n, refs)
    elif isinstance(noeud, dict):
        for cle, valeur in noeud.items():
            if cle in ("bindingId", "sourceBindingId") and isinstance(valeur, str):
                refs[valeur] = refs.get(valeur, 0) + 1
            else:
                _compter_refs(valeur, refs)


def _non_finis(noeud, chemin: str, sortie: list) -> None:
    """NaN et ±Infinity : Python les lit, le navigateur (JSON.parse) ne relirait plus le projet."""
    if isinstance(noeud, float) and not math.isfinite(noeud):
        sortie.append(f"{chemin} : nombre non fini ({noeud}).")
    elif isinstance(noeud, dict):
        for cle, valeur in noeud.items():
            _non_finis(valeur, f"{chemin}.{cle}", sortie)
    elif isinstance(noeud, list):
        for i, valeur in enumerate(noeud):
            _non_finis(valeur, f"{chemin}[{i}]", sortie)


def _liste(conteneur: dict, cle: str, ou: str, sortie: list) -> list:
    """Liste attendue sous `cle` (absente = vide) ; sinon un message et une liste vide pour poursuivre."""
    valeur = conteneur.get(cle, [])
    if isinstance(valeur, list):
        return valeur
    sortie.append(f"{ou} : {cle} doit être un tableau.")
    return []


# Phase 5 (TASK 17) : dates des automatisations de cellules, champs optionnels validés à l'identique par
# contrats.js (checkBindingDates). observed <= requested : jamais d'observation postérieure à la date demandée.
# dateRule.reference (facultative, interdite pour fixed) : date de départ fixe ; absente = project.reportingDate.
JOUR_ISO = re.compile(r"(19|20|21)\d{2}-\d{2}-\d{2}")
CLES_REGLE_DATE = {"report": ("kind",), "latest": ("kind",), "ytd": ("kind",), "fixed": ("kind", "date"),
                   "offset": ("kind", "n", "unit")}
UNITES_REGLE_DATE = ("days", "months", "years")
N_MAX_REGLE_DATE = 10000


def jour_iso(valeur) -> bool:
    if not isinstance(valeur, str) or not JOUR_ISO.fullmatch(valeur):
        return False
    try:
        datetime.strptime(valeur, "%Y-%m-%d")
    except ValueError:
        return False
    return True


# P9-07 (arbitrage du 12/11) : période d'une série de graphique reliée = dateRule de sa liaison « series » (sans
# performance) : début de l'historique (offset n ≥ 1, ytd, fixed) ; reference facultative = date de FIN fixe (absente = date du
# reporting), admise aussi avec fixed (période fixe : date ≤ reference) ; pas d'observation, sauf (08/12/2026) une série enregistrée avec sa
# fréquence : {requested: fin de période demandée, observed: dernière observation utilisée}. Parité avec contrats.js.
GENRES_PERIODE_GRAPHIQUE = ("offset", "ytd", "fixed")
# P10-25 (arbitrage du 23/11, extensions FACULTATIVES) : dateRule.end = fin RELATIVE { kind: offset, n 1..10000, unit } (début
# offset ou ytd ; exclusive de reference, la fin fixe) ; binding.frequency = fréquence des points affichés. Absentes = comportement historique.
FREQUENCES_GRAPHIQUE = ("source", "daily", "weekly", "monthly", "quarterly", "yearly")


def _erreurs_dates_liaison(b: dict, ou: str, sortie: list, genre_element: str | None = None) -> None:
    regle, obs = b.get("dateRule"), b.get("observation")
    o = f"{ou} : liaison {b.get('bindingId')}"
    periode = b.get("role") == "series" and genre_element == "chart" and not b.get("performance")
    if regle is not None:
        n = regle.get("n") if isinstance(regle, dict) else None
        if not isinstance(regle, dict):
            sortie.append(f"{o} : dateRule doit être un objet ou null.")
        elif ((b.get("role") != "cell" and not (b.get("role") == "series" and b.get("performance")) and not periode)
              or not isinstance(b.get("seriesId"), str) or not b["seriesId"]):
            sortie.append(f"{o} : dateRule réservée à une liaison de cellule ou de série de graphique reliée à une série.")
        elif not isinstance(regle.get("kind"), str) or regle["kind"] not in CLES_REGLE_DATE:
            sortie.append(f"{o} : dateRule.kind inconnu {str(regle.get('kind'))[:20]}.")
        elif periode and regle["kind"] not in GENRES_PERIODE_GRAPHIQUE:
            sortie.append(f"{o} : période de série de graphique : offset, ytd ou fixed attendu.")
        elif set(regle) != set(CLES_REGLE_DATE[regle["kind"]]) | ({"reference"} if (regle["kind"] != "fixed" or periode) and "reference" in regle else set()) | (
                {"end"} if periode and regle["kind"] != "fixed" and "end" in regle else set()):
            sortie.append(f"{o} : dateRule « {regle['kind']} » attend exactement {', '.join(CLES_REGLE_DATE[regle['kind']])}"
                          f"{'' if regle['kind'] == 'fixed' and not periode else ' (+ reference facultative)'}.")
        elif "reference" in regle and not jour_iso(regle["reference"]):
            sortie.append(f"{o} : dateRule.reference : date AAAA-MM-JJ attendue.")
        elif regle["kind"] == "fixed" and not jour_iso(regle["date"]):
            sortie.append(f"{o} : dateRule.date : date AAAA-MM-JJ attendue.")
        elif regle["kind"] == "offset" and not (isinstance(n, (int, float)) and not isinstance(n, bool) and math.isfinite(n)
                                                and float(n).is_integer() and (1 if periode else 0) <= n <= N_MAX_REGLE_DATE):
            sortie.append(f"{o} : dateRule.n : entier de {1 if periode else 0} à {N_MAX_REGLE_DATE} attendu.")
        elif regle["kind"] == "offset" and regle["unit"] not in UNITES_REGLE_DATE:
            sortie.append(f"{o} : dateRule.unit : days, months ou years attendu.")
        elif periode and regle["kind"] == "fixed" and "reference" in regle and regle["date"] > regle["reference"]:
            sortie.append(f"{o} : période de série : début postérieur à la fin (reference).")
        elif "end" in regle and "reference" in regle:
            sortie.append(f"{o} : période de série : end (fin relative) et reference (fin fixe) sont exclusives.")
        elif "end" in regle and not (isinstance(regle["end"], dict) and set(regle["end"]) == {"kind", "n", "unit"} and regle["end"]["kind"] == "offset"
                                     and isinstance(regle["end"]["n"], (int, float)) and not isinstance(regle["end"]["n"], bool) and math.isfinite(regle["end"]["n"])
                                     and float(regle["end"]["n"]).is_integer() and 1 <= regle["end"]["n"] <= N_MAX_REGLE_DATE
                                     and regle["end"]["unit"] in UNITES_REGLE_DATE):
            sortie.append(f"{o} : dateRule.end : {{ kind: offset, n entier de 1 à {N_MAX_REGLE_DATE}, unit days/months/years }} attendu.")
    if "frequency" in b and (not (b.get("role") == "series" and genre_element == "chart" and not b.get("performance") and isinstance(regle, dict))
                             or b["frequency"] not in FREQUENCES_GRAPHIQUE):
        sortie.append(f"{o} : frequency : {', '.join(FREQUENCES_GRAPHIQUE)} attendu, sur une série de graphique à période.")
    if obs is not None:
        if not isinstance(obs, dict) or set(obs) != {"requested", "observed"}:
            sortie.append(f"{o} : observation attend exactement requested et observed.")
        elif periode and "frequency" not in b:   # 08/12/2026 : avec fréquence = fin demandée / dernière observation de l'actualisation
            sortie.append(f"{o} : observation non prévue pour la période d’une série de graphique sans fréquence.")
        elif regle is None:
            sortie.append(f"{o} : observation sans dateRule.")
        elif not jour_iso(obs["requested"]) or not jour_iso(obs["observed"]):
            sortie.append(f"{o} : observation : dates AAAA-MM-JJ attendues.")
        elif obs["observed"] > obs["requested"]:
            sortie.append(f"{o} : observation postérieure à la date demandée.")


ID_AUTOMATISATION = re.compile(r"axl-[A-Za-z0-9_-]{1,64}")
_CLES_LIAISON_EXCEL = {"automationId", "name", "kind", "source", "keys", "lastRefresh", "scales", "identity"}
_CLES_SOURCE_EXCEL = {"root", "path", "sheet", "objectType", "objectName", "scope"}
_CLES_CORRESPONDANCES = {"columns": "columnKey", "rows": "rowKey", "series": "seriesKey", "slices": "sliceKey"}
_TEXTE_EXCEL = re.compile(r"[^\x00-\x1f\x7f-\x9f﻿]+")
_HEX64 = re.compile(r"[0-9a-f]{64}")


def _texte_excel(v, maxi: int) -> bool:
    return isinstance(v, str) and 1 <= len(v) <= maxi and bool(_TEXTE_EXCEL.fullmatch(v)) and bool(v.strip())


def erreurs_liaison_excel(el: dict, err) -> None:
    """P9-12 : contrat de `excelLink` (même règle que contrats.js › validateExcelLink). Une seule source d'automatisation
    par objet (A5) : un objet relié à Excel ne porte aucune série DataLoader. Aucun chemin absolu : racine + relatif."""
    x = el.get("excelLink")
    if not isinstance(x, dict) or set(x) - _CLES_LIAISON_EXCEL or not {"automationId", "name", "kind", "source", "keys"} <= set(x):
        err("objet { automationId, name, kind, source, keys, lastRefresh } attendu.")
        return
    if not (isinstance(x["automationId"], str) and ID_AUTOMATISATION.fullmatch(x["automationId"])):
        err("automationId invalide (axl-…).")
    if not _texte_excel(x["name"], 80):
        err("name : texte de 1 à 80 caractères attendu.")
    if x["kind"] not in ("table", "chart") or x["kind"] != el.get("kind"):
        err("kind : « table » ou « chart », identique au type de l'objet.")
    s = x["source"]
    if not isinstance(s, dict) or set(s) != _CLES_SOURCE_EXCEL:
        err("source : { root, path, sheet, objectType, objectName, scope } attendu.")
    else:
        if not (isinstance(s["root"], str) and re.fullmatch(r"[A-Za-z0-9_-]{1,40}", s["root"])):
            err("source.root invalide.")
        p = s["path"]
        if not (isinstance(p, str) and 1 <= len(p) <= 400 and p.lower().endswith((".xlsx", ".xlsm"))
                and ":" not in p and not p.startswith(("/", "\\")) and not any(c in ("", ".", "..") for c in re.split(r"[\\/]", p))
                and not any(ord(c) < 32 for c in p)):
            err("source.path : chemin relatif .xlsx / .xlsm attendu (jamais de chemin absolu).")
        if not _texte_excel(s["sheet"], 31):
            err("source.sheet invalide.")
        attendus = ("chart",) if el.get("kind") == "chart" else ("table", "name")
        if s["objectType"] not in attendus:
            err(f"source.objectType : {' ou '.join(attendus)} attendu.")
        if not _texte_excel(s["objectName"], 255):
            err("source.objectName invalide.")
        if s["scope"] is not None and not _texte_excel(s["scope"], 31):
            err("source.scope : nom de feuille ou null attendu.")
    k = x["keys"]
    c = el.get("content") or {}
    existants = {"columns": [col.get("columnKey") for col in c.get("columns") or [] if isinstance(col, dict)],
                 "rows": [r.get("rowKey") for r in c.get("rows") or [] if isinstance(r, dict)],
                 "series": [ser.get("seriesKey") for ser in c.get("series") or [] if isinstance(ser, dict)],
                 "slices": [p.get("sliceKey") for p in c.get("slices") or [] if isinstance(p, dict)]}
    if not isinstance(k, dict) or set(k) - (set(_CLES_CORRESPONDANCES) | {"headerRow"}):
        err("keys : { columns, rows, headerRow, series, slices } attendu.")
    else:
        for nom in _CLES_CORRESPONDANCES:
            liste = k.get(nom)
            if liste is None:
                continue
            if not isinstance(liste, list) or not all(isinstance(e, list) and len(e) == 2 and isinstance(e[0], str)
                                                      and len(e[0]) <= 255 and isinstance(e[1], str) for e in liste):
                err(f"keys.{nom} : liste de [identité Excel, clé TRAME] attendue.")
                continue
            cibles = [e[1] for e in liste]
            if len(set(cibles)) != len(cibles) or any(cle not in existants[nom] for cle in cibles):
                err(f"keys.{nom} : clé TRAME inconnue ou en double.")
        if k.get("headerRow") is not None and k["headerRow"] not in existants["rows"]:
            err("keys.headerRow : ligne inconnue.")
    sc = x.get("scales")
    if sc is not None:   # D2 : convention numérique de chaque colonne / série (percent, plain, none, mixed:xxxxxxxx)
        permises = set(existants["columns"]) | set(existants["series"]) | {"slices"} | {f"{k}:x" for k in existants["series"]} | {"slices:x"}
        if not (isinstance(sc, dict) and all(n in permises and isinstance(v, str) and re.fullmatch(r"percent|plain|none|mixed:[0-9a-f]{8}", v)
                                             for n, v in sc.items())):
            err("scales : { clé TRAME : percent | plain | none | mixed:xxxxxxxx } attendu.")
    if "identity" in x and x["identity"] not in ("label", "position"):   # P11-37 : mode d'identification des lignes (absent = « label »)
        err("identity : « label » (libellé unique) ou « position » attendu.")
    lr = x.get("lastRefresh")
    if lr is not None and not (isinstance(lr, dict) and set(lr) == {"at", "sha256", "signature"} and isinstance(lr["at"], str)
                               and 1 <= len(lr["at"]) <= 40 and all(isinstance(lr[h], str) and _HEX64.fullmatch(lr[h]) for h in ("sha256", "signature"))):
        err("lastRefresh : { at, sha256, signature } ou null attendu.")
    if any(isinstance(b, dict) and b.get("seriesId") is not None for b in el.get("bindings") or []):
        err("un objet relié à Excel ne peut pas être relié aussi au DataLoader (une seule source d'automatisation).")


ID_SLIDE_MODELE = re.compile(r"sm-[0-9a-f]{12}")
CODE_FONDS = re.compile(r"[A-Z0-9]{2,12}")


def _entier_positif(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 1_000_000


def template_ref_valide(ref) -> bool:
    """Slides modèles : { templateId, version, params: { fonds?, date? }, ignoredVersion? } exactement (même règle que
    contrats.js › validTemplateRef)."""
    if not isinstance(ref, dict) or not {"templateId", "version", "params"} <= set(ref) \
            or set(ref) - {"templateId", "version", "params", "ignoredVersion"}:
        return False
    params = ref["params"]
    return bool(isinstance(ref["templateId"], str) and ID_SLIDE_MODELE.fullmatch(ref["templateId"])
                and _entier_positif(ref["version"])
                and ("ignoredVersion" not in ref or _entier_positif(ref["ignoredVersion"]))
                and isinstance(params, dict) and not set(params) - {"fonds", "date"}
                and ("fonds" not in params or (isinstance(params["fonds"], str) and CODE_FONDS.fullmatch(params["fonds"])))
                and ("date" not in params or jour_iso(params["date"])))


NOTES_MAX = 10_000
_NOTES_CONTROLE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def notes_valides(v) -> bool:
    """Notes de l'orateur d'une slide (clé facultative `notes`, absente = aucune) : texte brut non vide de 1 à 10 000
    caractères (points de code), lignes séparées par \\n, sans caractère de contrôle autre que \\n et \\t (même règle que
    contrats.js › validNotes)."""
    return isinstance(v, str) and 0 < len(v) <= NOTES_MAX and not _NOTES_CONTROLE.search(v)


def normaliser_notes(v) -> str | None:
    """Notes lues d'un fichier : fins de ligne en \\n, caractères de contrôle retirés (saut de ligne PowerPoint \\x0b → \\n),
    blancs de début et de fin ôtés, 10 000 caractères au plus ; None si rien ne reste."""
    if not isinstance(v, str):
        return None
    t = v.replace("\r\n", "\n").replace("\r", "\n").replace("\x0b", "\n")
    t = _NOTES_CONTROLE.sub("", t).strip()[:NOTES_MAX].rstrip()
    return t or None


# Date d'arrêté d'une présentation (08/12/2026) : « previous-business-day » = clôture du jour ouvré précédent (Réunion de gestion)
PIT_ANCRES = ("previous-business-day",)


def cadre_dans_espace(x, y, l, h) -> bool:
    """P12-17 : un élément peut dépasser de la slide ou en être entièrement sorti (comme PowerPoint) ; seules les valeurs
    non finies, nulles ou aberrantes (au-delà de ±ETENDUE slides) sont refusées. Même règle que contrats.js."""
    if not all(math.isfinite(v) for v in (x, y, l, h)):
        return False
    return 0 < l <= ETENDUE + EPS and 0 < h <= ETENDUE + EPS and x >= -ETENDUE - EPS and y >= -ETENDUE - EPS \
        and x + l <= ETENDUE + EPS and y + h <= ETENDUE + EPS


def erreurs(projet) -> list[str]:
    """Écarts au schéma ; liste vide si le projet est cohérent."""
    if not isinstance(projet, dict):
        return ["Projet absent ou invalide."]
    sortie = []
    from . import calculations
    sortie.extend(calculations.errors(projet))
    _non_finis(projet, "projet", sortie)
    if projet.get("schemaVersion") != SCHEMA:
        sortie.append(f"schemaVersion inattendue : {projet.get('schemaVersion')} ({SCHEMA} attendu ; un projet poc-1 doit être migré).")
    if not ID_PROJET.fullmatch(str(projet.get("projectId") or "")):
        sortie.append("projectId manquant ou invalide.")
    if not isinstance(projet.get("name"), str) or not projet["name"].strip():
        sortie.append("Nom de projet manquant.")
    if projet.get("sourceKind") not in SOURCES:
        sortie.append(f"sourceKind invalide : {projet.get('sourceKind')}")
    if projet.get("reportingDate") is not None and not jour_iso(projet["reportingDate"]):
        sortie.append("reportingDate : date AAAA-MM-JJ ou null attendue.")
    if projet.get("pitAnchor") is not None and projet["pitAnchor"] not in PIT_ANCRES and not jour_iso(projet["pitAnchor"]):
        sortie.append("pitAnchor : « previous-business-day », date AAAA-MM-JJ ou null attendu.")
    taille =projet.get("slideSize") or {}
    if not all(isinstance(taille.get(k), (int, float)) and 100 <= taille[k] <= 5000 for k in ("widthPt", "heightPt")):
        sortie.append("slideSize invalide (largeur et hauteur en points, de 100 à 5000).")
    if not isinstance(projet.get("slides"), list):
        return sortie + ["slides doit être un tableau."]
    vus = {"slide": set(), "element": set(), "binding": set(), "automation": set()}

    def unique(genre, valeur, ou):
        if not isinstance(valeur, str) or not valeur:
            sortie.append(f"{ou} : identifiant {genre} manquant.")
        elif valeur in vus[genre]:
            sortie.append(f"{ou} : identifiant {genre} dupliqué {valeur}.")
        vus[genre].add(valeur)

    def element(el, ou):
        """Règles d'un élément (slide ou décor d'une disposition) ; identifiants uniques dans tout le projet."""
        unique("element", el.get("elementId"), ou)
        for key in ('groupId', 'lastGroupId'):
            value = el.get(key)
            if key in el and value is not None and not (isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9_-]{1,80}', value)):
                sortie.append(f'{key} invalide.')
        # P8-06 : nom de groupe facultatif (None = absent), même règle que contrats.js › validGroupName
        if 'groupName' in el and el['groupName'] is not None:
            nom = el['groupName']
            if not (isinstance(nom, str) and re.fullmatch(r'[^\x00-\x1f\x7f-\x9f\ufeff]{1,120}', nom) and nom.strip()):
                sortie.append(f"{ou} : groupName invalide (texte non vide de 1 à 120 caractères, sans caractère de contrôle).")
            elif not (isinstance(el.get('groupId'), str) and el['groupId']):
                sortie.append(f"{ou} : groupName sans groupe (groupId absent).")
        if el.get("fixedFrame") is not None:   # P12-33 : Cadre fixe (clé facultative, absente = mode normal), même règle que contrats.js
            if not isinstance(el["fixedFrame"], bool):
                sortie.append(f"{ou} : fixedFrame doit être un booléen.")
            elif el["fixedFrame"] and el.get("kind") != "table":
                sortie.append(f"{ou} : fixedFrame réservé aux tableaux.")
        if el.get("excelLink") is not None:   # P9-12 : automatisation Excel (clé facultative, absente = aucune)
            if isinstance(el["excelLink"], dict) and isinstance(el["excelLink"].get("automationId"), str):
                unique("automation", el["excelLink"]["automationId"], ou)
            erreurs_liaison_excel(el, lambda m, ou=ou: sortie.append(f"{ou} : excelLink : {m}"))
        if el.get("queryLink") is not None:   # 09/12/2026 : objet Query (clé facultative, absente = aucune)
            from . import query_source
            if isinstance(el["queryLink"], dict) and isinstance(el["queryLink"].get("automationId"), str):
                unique("automation", el["queryLink"]["automationId"], ou)
            query_source.erreurs_liaison_query(el, lambda m, ou=ou: sortie.append(f"{ou} : queryLink : {m}"))
        if el.get("tableLink") is not None:   # P12-12 : graphique relié à un tableau (clé facultative, absente = aucun)
            from .table_chart_link import erreurs_lien_tableau
            erreurs_lien_tableau(el, lambda m, ou=ou: sortie.append(f"{ou} : {m}"))
        if el.get("kind") not in GENRES:
            sortie.append(f"{ou} : kind invalide {el.get('kind')}")
        disp = el.get("layout") or {}
        valeurs = [disp.get(k) for k in ("x", "y", "width", "height")]
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in valeurs):
            sortie.append(f"{ou} : layout incomplet.")
        else:
            if not cadre_dans_espace(*valeurs):
                sortie.append(f"{ou} : layout hors de l'espace de travail (valeurs non finies, nulles ou aberrantes).")
        liaisons = el.get("bindings")
        if not isinstance(liaisons, list):
            sortie.append(f"{ou} : bindings doit être un tableau.")
            return
        contenu, style = el.get("content"), el.get("style")
        if not isinstance(contenu, dict) or not isinstance(style if style is not None else {}, dict):
            sortie.append(f"{ou} : content et style doivent être des objets.")
            return
        try:
            poc2.erreurs_element(el, lambda message, ou=ou: sortie.append(f"{ou} : {message}"))
        except (TypeError, AttributeError, KeyError, ValueError) as exc:   # structure imprévue : message, pas d'exception
            sortie.append(f"{ou} : structure illisible ({type(exc).__name__}).")
        refs: dict = {}
        _compter_refs(contenu, refs)
        if not all(isinstance(b, dict) for b in liaisons):
            sortie.append(f"{ou} : liaison invalide (objet attendu).")
            return
        for b in liaisons:
            unique("binding", b.get("bindingId"), ou)
            if refs.get(b.get("bindingId")) != 1:
                sortie.append(f"{ou} : liaison {b.get('bindingId')} référencée {refs.get(b.get('bindingId'), 0)} fois (attendu : 1).")
            if b.get("role") not in ROLES:
                sortie.append(f"{ou} : rôle de liaison invalide {b.get('role')}")
            if (b.get("seriesId") is None) != (b.get("universeId") is None):
                sortie.append(f"{ou} : seriesId et universeId vont ensemble ({b.get('bindingId')}).")
            _erreurs_dates_liaison(b, ou, sortie, el.get("kind"))
        for ref in refs:
            if not any(b.get("bindingId") == ref for b in liaisons):
                sortie.append(f"{ou} : référence à une liaison inexistante {ref}")
        if el.get("kind") == "chart":
            series = _liste(contenu, "series", ou, sortie)
            cles = [s.get("seriesKey") if isinstance(s, dict) else None for s in series]
            sources = {b.get("bindingId") for b in liaisons if b.get("seriesId")}
            for s in series:
                if isinstance(s, dict) and "synthetic" in s:
                    if el.get("tableLink") or s.get("bindingId") in sources:
                        sortie.append(f"{ou} : un benchmark interne ne peut pas porter une liaison de marché ou de tableau.")
                    if not isinstance(s.get("label"), str) or not s["label"].endswith(" (synthétique)"):
                        sortie.append(f"{ou} : le libellé du benchmark doit identifier la série synthétique.")
            styles = (style or {}).get("seriesStyles") or {}
            if None in cles or not isinstance(styles, dict) or set(cles) != set(styles):
                sortie.append(f"{ou} : seriesStyles ne correspond pas aux séries.")
            if len(cles) > MAX_SERIES:
                sortie.append(f"{ou} : plus de {MAX_SERIES} séries.")
        if el.get("kind") == "table":
            colonnes = {c.get("columnKey") if isinstance(c, dict) else None for c in _liste(contenu, "columns", ou, sortie)}
            for rang in _liste(contenu, "rows", ou, sortie):
                cellules = rang.get("cells", {}) if isinstance(rang, dict) else None
                if not isinstance(cellules, dict):
                    sortie.append(f"{ou} : ligne de tableau invalide (cells objet attendu).")
                elif set(cellules) - colonnes:
                    sortie.append(f"{ou} : cellule hors colonne.")

    group_owners = set()
    for diapo in projet["slides"]:
        if not isinstance(diapo, dict) or not isinstance(diapo.get("elements"), list):
            sortie.append("Slide sans liste d'éléments.")
            continue
        unique("slide", diapo.get("slideId"), "Slide")
        groups = {}
        for index, el in enumerate(diapo['elements']):
            if not isinstance(el, dict):
                continue
            if isinstance(el.get('groupId'), str) and el['groupId']:
                groups.setdefault(el['groupId'], []).append(index)
        for gid, indices in groups.items():
            if gid in group_owners or len(indices) < 2 or indices[-1] - indices[0] + 1 != len(indices):
                sortie.append('Groupe attendu sur une slide, au moins deux membres contigus.')
            noms = [diapo['elements'][i].get('groupName') for i in indices]   # P8-06 : un seul nom, ou aucun
            if any(n != noms[0] for n in noms):
                sortie.append(f"Groupe {gid} : groupName différent selon les membres (même nom sur tous les membres, ou aucun).")
            group_owners.add(gid)
        if "orientation" in diapo and diapo["orientation"] not in ("portrait", "landscape"):
            sortie.append(f"{diapo.get('slideId')} : orientation portrait ou landscape attendue.")
        if "templateRef" in diapo and not template_ref_valide(diapo["templateRef"]):   # slide insérée depuis une slide modèle
            sortie.append(f"{diapo.get('slideId')} : templateRef invalide.")
        if "notes" in diapo and not notes_valides(diapo["notes"]):   # notes de l'orateur
            sortie.append(f"{diapo.get('slideId')} : notes : texte de 1 à {NOTES_MAX} caractères attendu, sans caractère de contrôle.")
        if not poc2.couleur_valide(diapo.get("background")):
            sortie.append(f"{diapo.get('slideId')} : background : couleur #RRGGBB ou null attendue (reçu {diapo.get('background')!r:.40}).")
        for el in diapo["elements"]:
            if not isinstance(el, dict):
                sortie.append(f"{diapo.get('slideId')} : élément invalide.")
                continue
            element(el, f"{diapo.get('slideId')}/{el.get('elementId')}")
    structure.erreurs_structure(projet, sortie, element)   # contrat v1.4 (T05.28) : sections, masquées, dispositions
    for diapo in projet["slides"]:   # T05.22 : un connecteur attaché désigne un objet de sa slide
        if isinstance(diapo, dict) and isinstance(diapo.get("elements"), list):
            poc2.erreurs_connecteurs(diapo, sortie.append)
    return sortie


# -- résumé pour l'accueil ----------------------------------------------------------------

def resume(projet: dict) -> dict:
    liaisons = [b for d in projet["slides"] for e in d["elements"] for b in e.get("bindings", [])]
    trame = projet.get("trame") or {}
    return {
        "projectId": projet["projectId"], "name": projet["name"], "sourceKind": projet["sourceKind"],
        "importedFileName": projet.get("importedFileName"), "createdBy": projet.get("createdBy"),
        "createdAt": projet.get("createdAt"), "updatedAt": projet.get("updatedAt"),
        "slideCount": len(projet["slides"]), "n_liaisons": len(liaisons),
        "n_reliees": sum(1 for b in liaisons if b.get("seriesId")),
        "mainteneur": trame.get("mainteneur", ""), "suppleant": trame.get("suppleant", ""),
        "modifie_par": trame.get("modifie_par", ""), "depot_id": trame.get("depot_id"),
        "revision": trame.get("revision", 0),   # P9-11 D1 : base des écritures du registre (accueil, Configuration)
        "slideModele": trame.get("slideModele") or _slide_modele_ancienne(projet),   # masquée des récentes (08/12/2026)
        "reference": bool(trame.get("reference")),   # deck de référence (« 2 - MODELE FUND_A ») : masqué des récentes, gardé dans l'historique
    }


def _slide_modele_ancienne(projet: dict) -> str | None:
    """Présentation de travail « Modèle : nom » créée avant le marquage trame.slideModele : une slide, templateRef sans paramètre."""
    if projet.get("sourceKind") != "template" or not str(projet.get("name") or "").startswith("Modèle : ") or len(projet["slides"]) != 1:
        return None
    ref = projet["slides"][0].get("templateRef") if isinstance(projet["slides"][0], dict) else None
    return ref.get("templateId") if isinstance(ref, dict) and not ref.get("params") else None


# -- lecture, écriture ----------------------------------------------------------------------

def lister(reglages: Settings) -> list[dict]:
    sortie = []
    try:
        with _verrou(reglages):
            for chemin in reglages.projets.glob("prj-*.json") if reglages.projets.exists() else []:
                try:
                    brut = _lire(chemin, None)
                    if brut is not None:
                        sortie.append(resume(brut))
                except (ValueError, KeyError, TypeError):
                    continue   # fichier étranger ou illisible : ignoré plutôt que de casser la liste
    except fichiers.FichierOccupe as exc:   # jamais une liste incomplète présentée comme complète
        _occupe("Liste des présentations momentanément illisible, rien n'a été modifié : rechargez la page")(exc)
    return sorted(sortie, key=lambda r: r["updatedAt"] or "", reverse=True)


def lire(reglages: Settings, projet_id: str) -> dict | None:
    """Projet en `poc-2` (migré en mémoire s'il est encore `poc-1`) ; `None` s'il n'existe pas."""
    chemin = _chemin(reglages, projet_id)
    try:
        with _verrou(reglages):
            brut = None if chemin is None else _lire(chemin, None)
    except fichiers.FichierOccupe as exc:
        _occupe("Présentation momentanément illisible, rien n'a été modifié : réessayez")(exc)
    return None if brut is None else _migre(brut)


def trouver_par_depot(reglages: Settings, depot_id: str) -> str | None:
    """TASK 18 : projet créé par l'import `depot_id` (reprise d'un import dont le manifeste n'a pas été finalisé).
    P9-11 : un projet mis à la corbeille compte aussi (l'import ne doit jamais en recréer un second)."""
    with _verrou(reglages):
        dossiers = [d for d in (reglages.projets, _dossier_corbeille(reglages)) if d.exists()]
        for chemin in (c for d in dossiers for c in d.glob("prj-*.json") if not c.name.endswith(".meta.json")):
            try:
                brut = _lire(chemin, None)
            except ValueError:
                continue
            if isinstance(brut, dict) and (brut.get("trame") or {}).get("depot_id") == depot_id:
                return brut.get("projectId")
    return None


def _poser(reglages: Settings, projet: dict) -> dict:
    if projet.get('formulaSourceContract') and not (reglages.phase6_calculations and reglages.phase6_formula_sources):
        raise ProjetInvalide('Sources de formules désactivées sur ce serveur.')
    if projet.get('calculationContract') and not reglages.phase6_calculations:
        raise ProjetInvalide('Contrat de calcul non activé sur ce serveur : aucune sauvegarde.')
    _sortir_images(reglages, projet)
    problemes = erreurs(projet)
    if problemes:
        raise ProjetInvalide("Projet incohérent : " + " ; ".join(problemes[:5]))
    _ecrire(_chemin(reglages, projet["projectId"]), projet)
    return projet


def creer(reglages: Settings, projet: dict, auteur: str | None) -> dict:
    """Enregistre un projet neuf (vierge, importé ou issu d'un modèle)."""
    projet = _migre(projet)   # copie ; un projet poc-1 (ancien modèle, ancien import) est d'abord migré
    instant = maintenant()
    projet.update(schemaVersion=SCHEMA, createdAt=instant, updatedAt=instant, generatedAt=None,
                  createdBy=auteur_ref(auteur) or projet.get("createdBy"))
    projet.setdefault("slideSize", dict(DIAPO))
    projet["trame"] = {"mainteneur": "", "suppleant": "", **(projet.get("trame") or {}), "modifie_par": auteur or "", "revision": 0}
    try:
        with _verrou(reglages):
            return _poser(reglages, projet)
    except fichiers.FichierOccupe as exc:
        _occupe("La présentation n'a pas été créée")(exc)


def enregistrer(reglages: Settings, projet_id: str, projet: dict, auteur: str | None, base: int | None, calculation_contract: str | None = None, formula_source_contract: str | None = None) -> dict | None:
    """Remplace le contenu d'un projet existant.

    `base` est la révision de la version ouverte dans le navigateur : si le projet a été
    enregistré depuis (autre fenêtre, autre personne, page Configuration), l'enregistrement est refusé.
    TASK 18 : contrôle de révision et écriture dans la MÊME section exclusive ; un échec laisse le fichier intact.
    """
    try:
        return _enregistrer(reglages, projet_id, projet, auteur, base, calculation_contract, formula_source_contract)
    except fichiers.FichierOccupe as exc:
        _occupe("La présentation n'a pas été enregistrée : la version précédente est intacte sur le serveur et la "
                "vôtre reste ouverte ; réessayez d'enregistrer dans quelques secondes")(exc)


def _enregistrer(reglages: Settings, projet_id: str, projet: dict, auteur: str | None, base: int | None, calculation_contract: str | None = None, formula_source_contract: str | None = None) -> dict | None:
    with _verrou(reglages):
        actuel = lire(reglages, projet_id)
        if actuel is None:
            return None
        revision = (actuel.get("trame") or {}).get("revision", 0)
        if base is not None and base != revision:
            qui = (actuel.get("trame") or {}).get("modifie_par") or "quelqu'un d'autre"
            raise Conflit(f"Présentation enregistrée entre-temps par {qui} ({actuel.get('updatedAt')}) : "
                          "rechargez-la avant d'enregistrer.")
        if (actuel.get('calculationContract') or isinstance(projet,dict) and projet.get('calculationContract')) and calculation_contract != 'trame-calc-1':
            raise ProjetInvalide('Client sans capacité trame-calc-1 : sauvegarde refusée pour protéger les calculs.')
        if (actuel.get('formulaSourceContract') or isinstance(projet,dict) and projet.get('formulaSourceContract')) and formula_source_contract != 'trame-source-1':
            raise ProjetInvalide('Client sans capacité trame-source-1 : sources de formules protégées.')
        projet = copy.deepcopy(projet)
        if projet.get("projectId") != projet_id:
            raise ProjetInvalide("L'identifiant du projet ne correspond pas à l'adresse.")
        if projet.get("schemaVersion") != SCHEMA:   # G1 : contrôlé avant que le serveur ne réimpose sa version
            raise ProjetInvalide(f"schemaVersion inattendue : {projet.get('schemaVersion')} ({SCHEMA} attendu ; "
                                 "rechargez l'atelier, il est peut-être d'une version antérieure).")
        # ces champs appartiennent au serveur : le navigateur ne peut pas les réécrire
        for cle in ("createdAt", "createdBy", "sourceKind", "importedFileName", "schemaVersion"):
            projet[cle] = actuel.get(cle)
        projet["updatedAt"] = maintenant()
        projet["trame"] = {**(actuel.get("trame") or {}), "modifie_par": auteur or "", "revision": revision + 1}
        return _poser(reglages, projet)


def modifier_registre(reglages: Settings, projet_id: str, champs: dict) -> dict | None:
    """Mainteneur, suppléant et nom (page Configuration) ; ne touche pas au contenu.

    TASK 18 : la révision est incrémentée, comme pour un enregistrement : un atelier ouvert sur l'ancienne révision
    reçoit le conflit explicite (409) au lieu d'écraser le nouveau nom sans le dire.
    P9-11 D1 : `base` facultatif (révision lue par la page, comme `base` de PUT /api/projets/{id}) ; fourni, il est
    contrôlé dans la même section exclusive : une page ouverte avant une mise à la corbeille (ou toute autre écriture)
    reçoit 409 au lieu de renommer silencieusement la présentation restaurée. Omis : mode historique inchangé.
    """
    base = champs.get("base")
    if base is not None and (type(base) is not int or base < 0):
        raise ProjetInvalide("base : révision entière non négative ou null attendue.")
    try:
        with _verrou(reglages):
            chemin = _chemin(reglages, projet_id)
            projet = None if chemin is None else _lire(chemin, None)   # brut : pas de migration cachée (§ 10.4)
            if projet is None:
                return None
            trame = projet.setdefault("trame", {})
            if base is not None and base != trame.get("revision", 0):
                raise Conflit(f"Présentation modifiée entre-temps par {trame.get('modifie_par') or 'quelqu’un d’autre'} "
                              f"({projet.get('updatedAt')}) : rechargez la page avant de modifier son registre.")
            for cle in ("mainteneur", "suppleant"):
                if champs.get(cle) is not None:
                    trame[cle] = " ".join(str(champs[cle]).split())[:120]
            if champs.get("nom"):
                projet["name"] = " ".join(str(champs["nom"]).split())[:120]
            trame["revision"] = trame.get("revision", 0) + 1
            projet["updatedAt"] = maintenant()
            _ecrire(chemin, projet)
            return resume(projet)
    except fichiers.FichierOccupe as exc:
        _occupe("Le registre n'a pas été modifié")(exc)


def supprimer(reglages: Settings, projet_id: str) -> bool:
    chemin = _chemin(reglages, projet_id)
    if chemin is None:
        return False
    try:
        with _verrou(reglages):
            if not chemin.exists():
                return False
            fichiers.supprimer(chemin)
    except fichiers.FichierOccupe as exc:
        _occupe("La présentation n'a pas été supprimée")(exc)
    return True


# -- P9-11 : corbeille des présentations (suppression logique réversible) --------------------------------------------
# Supprimer une présentation la DÉPLACE (os.replace, atomique) de data/projets/ vers data/corbeille/ : rien n'est effacé
# (dépôt d'import et PPTX d'origine, commentaires, images, liaisons, formules : tout reste en place) ; la restauration
# remet le même fichier, même identifiant. La révision est incrémentée à chaque passage : une session du Workspace
# ouverte avant la suppression reçoit 404 tant que la présentation est dans la corbeille (aucune écriture ne la recrée),
# puis 409 après sa restauration (jamais d'écrasement silencieux). Aucune purge, aucune suppression définitive.

def _dossier_corbeille(reglages: Settings) -> Path:
    return reglages.data_dir / "corbeille"


def _chemin_corbeille(reglages: Settings, projet_id: str, meta: bool = False) -> Path | None:
    if not ID_PROJET.fullmatch(projet_id or ""):
        return None
    return _dossier_corbeille(reglages) / (f"{projet_id}.meta.json" if meta else f"{projet_id}.json")


def _perimer_commentaires(reglages: Settings, projet_id: str) -> None:
    """D1 : la révision du magasin de commentaires suit chaque passage par la corbeille (comme celle du projet), pour
    qu'une session ouverte avant la suppression reçoive 409 sur les commentaires aussi. Appelée sous le verrou, AVANT le
    déplacement : en cas d'échec rien n'est déplacé. Seule la révision change (entrées, réactions, historique gardés) ;
    un magasin absent est créé vide en révision 1 (la révision 0 d'une ancienne session n'est plus valable) ; un
    magasin illisible est laissé tel quel (il refuse déjà toute écriture)."""
    chemin = reglages.data_dir / "commentaires" / f"{projet_id}.json"
    try:
        etat = _lire(chemin, {"revision": 0, "entries": []})
    except ValueError:
        return
    if not isinstance(etat, dict) or type(etat.get("revision")) is not int or etat["revision"] < 0 or not isinstance(etat.get("entries"), list):
        return
    etat["revision"] += 1
    chemin.parent.mkdir(parents=True, exist_ok=True)
    fichiers.ecrire_json(chemin, etat)


def mettre_en_corbeille(reglages: Settings, projet_id: str, auteur: str | None = None, base: int | None = None) -> bool:
    """False : présentation inconnue. `Conflit` : le même identifiant est déjà dans la corbeille (rien modifié).
    P10.5-02 : `base` facultatif (révision lue) contrôlé dans la même section exclusive → `ConflitRevision` ; omis :
    comportement historique inchangé (accueil)."""
    chemin, cible, meta = _chemin(reglages, projet_id), _chemin_corbeille(reglages, projet_id), _chemin_corbeille(reglages, projet_id, True)
    if chemin is None:
        return False
    try:
        with _verrou(reglages):
            projet = _lire(chemin, None) if chemin.exists() else None   # brut : aucune migration cachée
            if projet is None:
                return False
            if base is not None and base != (projet.get("trame") or {}).get("revision", 0):
                raise ConflitRevision("La présentation a été modifiée : relire la révision actuelle, rien n'a été modifié.",
                                      (projet.get("trame") or {}).get("revision", 0))
            if cible.exists():
                raise Conflit("Une présentation de même identifiant est déjà dans la corbeille : rien n'a été modifié.")
            _perimer_commentaires(reglages, projet_id)   # D1 : commentaires périmés eux aussi, avant tout déplacement
            trame = projet.setdefault("trame", {})
            trame["revision"] = trame.get("revision", 0) + 1   # avant le déplacement : les anciennes sessions sont périmées
            _ecrire(chemin, projet)
            cible.parent.mkdir(parents=True, exist_ok=True)
            fichiers.avec_reprises(lambda: os.replace(chemin, cible), f"Mise à la corbeille de {chemin.name}")
            try:
                fichiers.ecrire_json(meta, {"supprimeLe": maintenant(), "supprimePar": " ".join(str(auteur or "").split())[:120]})
            except OSError as exc:   # métadonnée d'affichage seulement : la présentation est bien à l'abri
                _journal.warning("Corbeille : date de suppression de %s non écrite (%s).", projet_id, exc)
    except fichiers.FichierOccupe as exc:
        _occupe("La présentation n'a pas été mise à la corbeille")(exc)
    return True


def lister_corbeille(reglages: Settings) -> list[dict]:
    """Présentations de la corbeille (résumé + date et auteur de la suppression), plus récentes en premier."""
    sortie, dossier = [], _dossier_corbeille(reglages)
    try:
        with _verrou(reglages):
            for chemin in sorted(dossier.glob("prj-*.json")) if dossier.exists() else []:
                if chemin.name.endswith(".meta.json"):
                    continue
                try:
                    brut = _lire(chemin, None)
                    if brut is None:
                        continue
                    meta = _lire(chemin.with_name(chemin.stem + ".meta.json"), None) or {}
                    sortie.append({**resume(brut), "supprimeLe": meta.get("supprimeLe"), "supprimePar": meta.get("supprimePar") or ""})
                except (ValueError, KeyError, TypeError):
                    continue   # fichier étranger ou illisible : ignoré, jamais effacé
    except fichiers.FichierOccupe as exc:
        _occupe("Corbeille momentanément illisible, rien n'a été modifié : rechargez la page")(exc)
    return sorted(sortie, key=lambda r: r["supprimeLe"] or "", reverse=True)


def lire_corbeille(reglages: Settings, projet_id: str) -> dict | None:
    cible = _chemin_corbeille(reglages, projet_id)
    try:
        with _verrou(reglages):
            brut = None if cible is None or not cible.exists() else _lire(cible, None)
    except fichiers.FichierOccupe as exc:
        _occupe("Présentation de la corbeille momentanément illisible : réessayez")(exc)
    return None if brut is None else _migre(brut)


def restaurer(reglages: Settings, projet_id: str, base: int | None = None) -> dict | None:
    """La présentation d'origine revient (même fichier, même identifiant). None : absente de la corbeille ; `Conflit` :
    une présentation active porte cet identifiant (rien modifié). P10.5-02 : `base` facultatif (révision dans la
    corbeille) → `ConflitRevision` ; omis : comportement historique inchangé."""
    cible, chemin, meta = _chemin_corbeille(reglages, projet_id), _chemin(reglages, projet_id), _chemin_corbeille(reglages, projet_id, True)
    if cible is None:
        return None
    try:
        with _verrou(reglages):
            projet = _lire(cible, None) if cible.exists() else None
            if projet is None:
                return None
            if base is not None and base != (projet.get("trame") or {}).get("revision", 0):
                raise ConflitRevision("La présentation a été modifiée dans la corbeille : relire sa révision, rien n'a été modifié.",
                                      (projet.get("trame") or {}).get("revision", 0))
            if chemin.exists():
                raise Conflit("Une présentation active porte déjà cet identifiant : restauration refusée, rien n'a été modifié.")
            _perimer_commentaires(reglages, projet_id)   # D1 : une ancienne session reçoit 409 sur les commentaires aussi
            trame = projet.setdefault("trame", {})
            trame["revision"] = trame.get("revision", 0) + 1   # une ancienne session reçoit 409, jamais d'écrasement
            _ecrire(cible, projet)
            chemin.parent.mkdir(parents=True, exist_ok=True)
            fichiers.avec_reprises(lambda: os.replace(cible, chemin), f"Restauration de {cible.name}")
            if meta.exists():
                try:
                    fichiers.supprimer(meta)
                except OSError as exc:   # sans effet : ignorée par la liste dès que le projet n'y est plus
                    _journal.warning("Corbeille : métadonnée de %s non retirée (%s).", projet_id, exc)
            return resume(projet)
    except fichiers.FichierOccupe as exc:
        _occupe("La présentation n'a pas été restaurée")(exc)


# -- fabriques ------------------------------------------------------------------------------

def diapo_vierge() -> dict:
    return {"slideId": nouvel_id("sld"), "name": None, "background": "#FFFFFF", "elements": []}


def vierge(nom: str | None = None) -> dict:
    return {"schemaVersion": SCHEMA, "projectId": nouvel_id("prj"), "name": (nom or "Nouvelle présentation")[:120],
            "isMock": False, "sourceKind": "blank", "importedFileName": None, "slideSize": dict(DIAPO),
            "slides": [diapo_vierge()]}


def _renouveler(noeud, correspondance: dict) -> None:
    if isinstance(noeud, list):
        for n in noeud:
            _renouveler(n, correspondance)
    elif isinstance(noeud, dict):
        for cle, valeur in noeud.items():
            if cle in ("bindingId", "sourceBindingId") and isinstance(valeur,str) and valeur in correspondance:
                noeud[cle] = correspondance[valeur]
            else:
                _renouveler(valeur, correspondance)


def copie(projet: dict, nom: str | None = None) -> dict:
    """Copie à nouvelles identités (slides, éléments, liaisons) ; les séries reliées sont conservées."""
    projet = copy.deepcopy(projet)
    projet["projectId"] = nouvel_id("prj")
    projet["name"] = (nom or f"{projet['name']} (copie)")[:120]
    diapos = {}
    decors = [el for d in projet.get("layouts") or [] for el in d.get("decor") or []]   # contrat v1.4
    elements = [el for diapo in projet["slides"] for el in diapo["elements"]] + decors
    anciens = [el["elementId"] for el in elements]   # T05.22 : connecteurs remappés vers les copies
    groupes = {}
    for el in elements:
        for key in ('groupId', 'lastGroupId'):
            if el.get(key):
                groupes.setdefault(el[key], nouvel_id('grp'))
                el[key] = groupes[el[key]]
    for diapo in projet["slides"]:
        diapos[diapo["slideId"]] = diapo["slideId"] = nouvel_id("sld")
    for el in elements:
        el["elementId"] = nouvel_id("el")
        if isinstance(el.get("excelLink"), dict):   # P9-12 (A11) : liaison conservée, nouvelle identité d'automatisation
            el["excelLink"]["automationId"] = nouvel_id("axl")
        if isinstance(el.get("queryLink"), dict):   # objet Query : définition et paramètres gardés, nouvelle identité
            el["queryLink"]["automationId"] = nouvel_id("aql")
        correspondance = {}
        for b in el.get("bindings", []):
            correspondance[b["bindingId"]] = nouvel_id("bnd")
            b["bindingId"] = correspondance[b["bindingId"]]
        _renouveler(el.get("content"), correspondance)
    correspondance_elements = dict(zip(anciens, (el["elementId"] for el in elements)))
    poc2.relier_copies(elements, correspondance_elements)
    for el in elements:   # P12-12 : graphiques reliés à un tableau, remappés sur les copies de la présentation
        lien = el.get("tableLink")
        if isinstance(lien, dict) and lien.get("tableElementId") in correspondance_elements:
            lien["tableElementId"] = correspondance_elements[lien["tableElementId"]]
    for section in projet.get("sections") or []:   # contrat v1.4 : nouvelles identités, mêmes slides de départ
        section["sectionId"] = nouvel_id("sec")
        section["startSlideId"] = diapos.get(section["startSlideId"], section["startSlideId"])
    trame = projet.get("trame") or {}
    projet["trame"] = {"mainteneur": trame.get("mainteneur", ""), "suppleant": trame.get("suppleant", "")}
    return projet


def dupliquer(reglages: Settings, projet_id: str, auteur: str | None) -> dict | None:
    source = lire(reglages, projet_id)
    return None if source is None else creer(reglages, copie(source), auteur)


# -- modèles -------------------------------------------------------------------------------

def lister_modeles(reglages: Settings) -> list[dict]:
    try:
        with _verrou(reglages):
            modeles = _lire(reglages.modeles, [])
    except fichiers.FichierOccupe as exc:
        _occupe("Liste des modèles momentanément illisible, rien n'a été modifié : rechargez la page")(exc)
    return [{k: m[k] for k in ("templateId", "name", "savedAt", "auteur", "sourceProjectId")} for m in modeles]


def enregistrer_modele(reglages: Settings, projet: dict, nom: str, auteur: str | None) -> dict:
    if projet.get('formulaSourceContract') and not (reglages.phase6_calculations and reglages.phase6_formula_sources):
        raise ProjetInvalide('Sources de formules désactivées sur ce serveur.')
    if projet.get('calculationContract') and not reglages.phase6_calculations:
        raise ProjetInvalide('Contrat de calcul non activé : modèle non enregistré.')
    projet = copy.deepcopy(projet)
    _sortir_images(reglages, projet)
    problemes = erreurs(projet)
    if problemes:
        raise ProjetInvalide("Modèle incohérent : " + " ; ".join(problemes[:5]))
    modele = {"templateId": nouvel_id("tpl"), "name": " ".join(str(nom or projet["name"]).split())[:120],
              "savedAt": maintenant(), "auteur": auteur or "", "sourceProjectId": projet["projectId"], "snapshot": projet}
    try:
        with _verrou(reglages):
            modeles = _lire(reglages.modeles, [])
            modeles.append(modele)
            _ecrire(reglages.modeles, modeles)
    except fichiers.FichierOccupe as exc:
        _occupe("Le modèle n'a pas été enregistré")(exc)
    return {k: modele[k] for k in ("templateId", "name", "savedAt", "auteur", "sourceProjectId")}


def depuis_modele(reglages: Settings, modele_id: str, auteur: str | None) -> dict | None:
    try:
        with _verrou(reglages):
            modeles = _lire(reglages.modeles, [])
    except fichiers.FichierOccupe as exc:
        _occupe("La présentation n'a pas été créée : modèles momentanément illisibles")(exc)
    modele = next((m for m in modeles if m["templateId"] == modele_id), None)
    if modele is None:
        return None
    projet = copie(_migre(modele["snapshot"]), nom=modele["name"])
    projet.update(sourceKind="template", importedFileName=None)
    return creer(reglages, projet, auteur)


def supprimer_modele(reglages: Settings, modele_id: str) -> bool:
    if not ID_MODELE.fullmatch(modele_id or ""):
        return False
    try:
        with _verrou(reglages):
            modeles = _lire(reglages.modeles, [])
            restants = [m for m in modeles if m["templateId"] != modele_id]
            if len(restants) != len(modeles):
                _ecrire(reglages.modeles, restants)
    except fichiers.FichierOccupe as exc:
        _occupe("Le modèle n'a pas été supprimé")(exc)
    return len(restants) != len(modeles)
