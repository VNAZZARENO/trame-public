"""Schéma `poc-2` côté serveur : texte structuré, migration `poc-1 → poc-2`, règles G3 à G8.

Référence : contrat commun `POC2_CONTRAT_COMMUN.md` v1.1 (Agent 1 / Agent 2). Le navigateur applique les mêmes
règles (`static/js/atelier/contrats.js`) ; les fixtures communes (`tests/contrat_poc2/fixtures/`) vérifient que
les deux côtés prennent les mêmes décisions. Les messages du serveur sont libres (contrat § 9.3).

Les expressions sont évaluées par `fullmatch` : en Python, `$` accepte un saut de ligne final (« #FFFFFF\\n »),
que le navigateur refuse.
"""
from __future__ import annotations

import copy
import math
import re
from datetime import date

VERSION = "poc-2"
VERSIONS_LISIBLES = ("poc-1", "poc-2")

HEX = re.compile(r"#[0-9A-Fa-f]{6}")
CLE_COULEUR = re.compile(r".*(color|fill|stroke|background)", re.I | re.S)
SRC_DONNEES = re.compile(r"data:image/(png|jpeg|jpg|gif|webp|svg\+xml);base64,.*", re.S)
SRC_FICHIER = re.compile(r"api/images/[0-9a-f]{24}\.(png|jpg|gif|webp|svg)")
CLE_LOCALE = re.compile(r"[A-Za-z0-9_-]{1,64}")
DEVISE = re.compile(r"[A-Z]{3}")
DATE_ISO = re.compile(r"\d{4}-\d{2}-\d{2}")

TYPES_GRAPHE = ("line", "column", "bar", "area", "pie", "doughnut", "scatter")
GENRES_X = ("date", "category", "number")
CAMEMBERTS = ("pie", "doughnut")
ARCS = ("full", "half")   # style.pie.arc (P6-15, proposition) : anneau complet ou demi-anneau
COMBINABLES = ("column", "line", "area")
EMPILEMENTS, EMPILABLES = ("stacked", "percent"), ("column", "bar", "area")   # v1.5 proposée (T05.26) : empilement
FORMATS = ("text", "number", "percent", "bps", "currency", "date")
NUMEROTATIONS = ("arabicPeriod", "arabicParenR", "alphaLcPeriod", "alphaUcPeriod", "alphaLcParenR",
                 "romanLcPeriod", "romanUcPeriod")
POSITIONS_ETIQUETTE = ("auto", "above", "below", "center", "insideEnd", "outsideEnd")
CONTENUS_ETIQUETTE = ("value", "category", "percent", "categoryPercent")
MAX_PARAGRAPHES, MAX_PASSAGES, MAX_CARACTERES, MAX_PARTS = 1000, 500, 20000, 12
# formes (T05.22) : géométries et connecteur ; une ligne et un connecteur n'ont qu'un trait (ni remplissage ni texte)
TYPES_FORME = ("rect", "roundRect", "ellipse", "line", "triangle", "rightTriangle", "diamond", "pentagon", "hexagon",
               "parallelogram", "trapezoid", "arrowRight", "arrowLeft", "arrowUp", "arrowDown", "arrowLeftRight",
               "arrowUpDown", "chevron", "homePlate", "connector", "freeform")
FORMES_TRAIT = ("line", "connector")
ROUTES = ("straight", "elbow", "curved")
SITES = ("top", "right", "bottom", "left")
POINTES = ("none", "triangle")
CLES_EXTREMITE = ("elementId", "site", "exit", "x", "y")

RAISON_TEXTE = "texte structuré poc-2 (une ligne = un paragraphe)"
RAISON_RETOUR = "retours chariot remplacés par des sauts de ligne"
RAISON_COULEUR = "couleur non conforme (#RRGGBB attendu)"
RAISON_IMAGE = "adresse d'image non conforme (fichier Trame ou données intégrées attendus)"


class MigrationRefusee(ValueError):
    """Projet illisible (M0) : la migration est refusée en entier, sans projet partiel."""


# -- texte structuré (§ 4.4, § 10.1 M3) -------------------------------------------------------

def paragraphes(lignes) -> list[dict]:
    """Une ligne = un paragraphe simple (§ 4.5) ; une ligne peut contenir des sauts `a:br` (« \\n »)."""
    return [{"runs": [{"text": ligne, "style": {}}], "level": 0, "list": None} for ligne in lignes]


def depuis_texte(texte: str) -> list[dict]:
    return paragraphes(texte.split("\n"))


def vers_texte(paras: list[dict]) -> str:
    """Projection `content.text` : passages concaténés, paragraphes séparés par « \\n », sans puces ni numéros."""
    return "\n".join("".join(r["text"] for r in p["runs"]) for p in paras)


# -- valeurs élémentaires --------------------------------------------------------------------------

def couleur_valide(valeur) -> bool:
    return valeur is None or (isinstance(valeur, str) and HEX.fullmatch(valeur) is not None)


def src_valide(src) -> bool:
    """Règle G8 : aucune image, donnée intégrée (sortie du JSON à l'enregistrement) ou fichier du serveur."""
    return src is None or (isinstance(src, str) and bool(SRC_DONNEES.fullmatch(src) or SRC_FICHIER.fullmatch(src)))


def _nombre(v, mini=-math.inf, maxi=math.inf) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and mini <= v <= maxi


def _entier(v, mini, maxi) -> bool:
    return _nombre(v, mini, maxi) and float(v).is_integer()


def _police(v) -> bool:
    return isinstance(v, str) and 1 <= len(v) <= 64 and not set(v) & set('"\\<>{};')


def _date(v) -> bool:
    if not isinstance(v, str) or not DATE_ISO.fullmatch(v):
        return False
    try:
        date.fromisoformat(v)
    except ValueError:
        return False
    return True


def couleurs_non_conformes(noeud, chemin: str = ""):
    """(conteneur, clé, chemin) de chaque feuille couleur non conforme, en profondeur, dans l'ordre des clés (G3, M4).

    Une feuille est une valeur qui n'est ni un objet ni un tableau ; un objet nommé « fill » (une `columnKey`, par
    exemple) n'en est pas une : on descend dedans.
    """
    if isinstance(noeud, dict):
        for cle, valeur in noeud.items():
            sous = f"{chemin}.{cle}" if chemin else cle
            if isinstance(valeur, (dict, list)):
                yield from couleurs_non_conformes(valeur, sous)
            elif CLE_COULEUR.fullmatch(cle) and not couleur_valide(valeur):
                yield noeud, cle, sous
    elif isinstance(noeud, list):
        for i, valeur in enumerate(noeud):
            yield from couleurs_non_conformes(valeur, f"{chemin}[{i}]")


# -- migration poc-1 → poc-2 (§ 10) ----------------------------------------------------------------

def _lisible(projet) -> None:
    """M0 : sinon `MigrationRefusee`, avant toute transformation."""
    if not isinstance(projet, dict):
        raise MigrationRefusee("projet absent ou non objet.")
    version = projet.get("schemaVersion")
    if version not in VERSIONS_LISIBLES:
        raise MigrationRefusee(f"schemaVersion inconnue : {version!r} (poc-1 ou poc-2 attendu).")
    if not isinstance(projet.get("slides"), list):
        raise MigrationRefusee("slides doit être un tableau.")
    for diapo in projet["slides"]:
        if not isinstance(diapo, dict) or not isinstance(diapo.get("elements"), list):
            raise MigrationRefusee("chaque slide doit être un objet avec un tableau elements.")
        for el in diapo["elements"]:
            if not isinstance(el, dict):
                raise MigrationRefusee(f"{diapo.get('slideId')} : élément non objet.")
            if version == "poc-1" and el.get("kind") == "text":
                ou = f"{diapo.get('slideId')}/{el.get('elementId')}"
                contenu = el.get("content")
                if not isinstance(contenu, dict) or not isinstance(contenu.get("text"), str):
                    raise MigrationRefusee(f"{ou} : texte poc-1 illisible (content.text chaîne attendu).")
                if "paragraphs" in contenu:
                    raise MigrationRefusee(f"{ou} : content.paragraphs présent dans un projet poc-1 (champ hors contrat).")


def _changement(slide_id, element_id, chemin, action, raison, **avant_apres) -> dict:
    return {"slideId": slide_id, "elementId": element_id, "path": chemin, "action": action, **avant_apres,
            "reason": raison}


def _migrer_element(el: dict, slide_id) -> list[dict]:
    """M2, M3, M4, M6 sur un élément déjà copié ; renvoie les entrées du rapport dans l'ordre du § 10.1."""
    changes, eid = [], el.get("elementId")
    if el.get("kind") == "text":
        contenu = el["content"]
        texte = contenu["text"].replace("\r\n", "\n").replace("\r", "\n")
        if texte != contenu["text"]:
            changes.append(_changement(slide_id, eid, "content.text", "normalized", RAISON_RETOUR,
                                       before=contenu["text"], after=texte))
            contenu["text"] = texte
        contenu["paragraphs"] = depuis_texte(texte)
        changes.append(_changement(slide_id, eid, "content.paragraphs", "added", RAISON_TEXTE))
    for conteneur, cle, chemin in list(couleurs_non_conformes(el)):
        changes.append(_changement(slide_id, eid, chemin, "replaced", RAISON_COULEUR, before=conteneur[cle], after=None))
        conteneur[cle] = None
    contenu = el.get("content")
    if el.get("kind") == "image" and isinstance(contenu, dict) and not src_valide(contenu.get("src")):
        changes.append(_changement(slide_id, eid, "content.src", "replaced", RAISON_IMAGE, before=contenu["src"], after=None))
        contenu["src"] = None
    return changes


# -- Phase 5 (P5-03, décisions du 28/10) : plus de ligne d'en-tête ni de bandes automatiques -----------
# A1 : l'en-tête affiché devient une VRAIE 1re ligne, ses couleurs et son gras écrits en styles explicites (même rendu).
# A2 : les bandes (zebra) deviennent des fonds de ligne explicites. A3 : un en-tête masqué garde ses intitulés dans
# columns[].header, sans affichage. Parité : contrats.js › migrateTableHeader (même règle, mêmes valeurs).
ENTETE_FOND, ENTETE_TEXTE, BANDE_FOND = "#1D4274", "#FFFFFF", "#F5F7FA"   # jetons CSS de l'ancien rendu (jetons.css)
CLES_ENTETE = ("headerBackground", "headerColor", "headerBold", "headerCellStyles", "bodyBandBackground")
RAISON_ENTETE = "tableau sans en-tête (P5) : rendu conservé en styles explicites"


def table_a_migrer(el) -> bool:
    st = el.get("style") if isinstance(el, dict) else None
    return (el.get("kind") == "table" and isinstance(st, dict)
            and (st.get("showHeader") is not False or st.get("zebra") is True or any(k in st for k in CLES_ENTETE)))


def _hauteur_entete(st: dict, colonnes: list) -> float:
    """Hauteur naturelle de l'ancien en-tête (table-render.js › naturalHeights : police × 1,2 + filet 0,75 + marges 4)."""
    taille = st.get("fontSizePt") or 11
    tailles = [((st.get("headerCellStyles") or {}).get(c) or {}).get("fontSizePt") or taille for c in colonnes]
    return round(min(400, max(4, max(tailles + [taille]) * 1.2 + 0.75 + 4)), 2)


def _sans_entete(el: dict, slide_id) -> list[dict]:
    contenu = el.get("content")
    if not table_a_migrer(el) or not isinstance(contenu, dict) or not isinstance(contenu.get("rows"), list) \
            or not isinstance(contenu.get("columns"), list) \
            or not all(isinstance(x, dict) for x in contenu["columns"] + contenu["rows"]):
        return []   # tableau illisible : laissé tel quel, la validation le signale
    st, eid = el["style"], el.get("elementId")
    if any(st.get(k) is not None and not isinstance(st.get(k), dict) for k in ("rowStyles", "cellStyles", "headerCellStyles")):
        return []
    avant = copy.deepcopy(st)   # rapport réversible : chaque clé de style changée, avec avant / après
    for k in ("rowStyles", "cellStyles"):
        if st.get(k) is None:
            st.pop(k, None)
    lignes, colonnes = contenu["rows"], [c.get("columnKey") for c in contenu["columns"]]
    changes = []
    if st.get("zebra") is True:   # A2 : indices du corps AVANT l'ajout de la ligne d'en-tête
        bande = st.get("bodyBandBackground") or BANDE_FOND
        styles = st.setdefault("rowStyles", {})
        for i, rang in enumerate(lignes):
            if i % 2 == 1 and (styles.get(rang["rowKey"]) or {}).get("background") is None:
                styles.setdefault(rang["rowKey"], {})["background"] = bande
    if st.get("showHeader") is not False:   # A1
        pris = {r.get("rowKey") for r in lignes}
        cle = "r0" if "r0" not in pris else next(f"rh{n}" for n in range(1, len(pris) + 2) if f"rh{n}" not in pris)
        entetes = {c.get("columnKey"): c.get("header") for c in contenu["columns"]}
        lignes.insert(0, {"rowKey": cle, "cells": {k: {"value": entetes[k] if isinstance(entetes[k], str) else "", "bindingId": None}
                                                   for k in colonnes}})
        st.setdefault("rowStyles", {})[cle] = {"background": st.get("headerBackground") or ENTETE_FOND,
                                               "color": st.get("headerColor") or ENTETE_TEXTE,
                                               "bold": st.get("headerBold") is not False,
                                               "heightPt": _hauteur_entete(st, colonnes)}
        propres = st.get("headerCellStyles") or {}
        st.setdefault("cellStyles", {})[cle] = {k: {**copy.deepcopy(propres.get(k) or {}),
                                                     "format": {"kind": "text", "decimals": 0, "currency": None}} for k in colonnes}
        changes.append(_changement(slide_id, eid, f"content.rows.@{cle}", "added", RAISON_ENTETE))
    for k in CLES_ENTETE:
        st.pop(k, None)
    st["showHeader"], st["zebra"] = False, False
    if not st.get("rowStyles"):
        st.pop("rowStyles", None)
    for k in ("showHeader", "zebra", "rowStyles", "cellStyles") + CLES_ENTETE:
        if k in avant and k not in st:
            changes.append(_changement(slide_id, eid, f"style.{k}", "removed", RAISON_ENTETE, before=avant[k]))
        elif k not in avant and k in st:
            changes.append(_changement(slide_id, eid, f"style.{k}", "added", RAISON_ENTETE, after=copy.deepcopy(st[k])))
        elif k in st and avant[k] != st[k]:
            changes.append(_changement(slide_id, eid, f"style.{k}", "converted", RAISON_ENTETE, before=avant[k],
                                       after=copy.deepcopy(st[k])))
    return changes


def migrer(projet) -> tuple[dict, dict]:
    """Copie migrée en `poc-2` et rapport `{from, to, changes}` ; l'entrée n'est jamais modifiée.

    Pure, déterministe, idempotente (un `poc-2` déjà migré est renvoyé égal, rapport vide). Ne modifie aucun
    identifiant, aucune liaison, aucune valeur de donnée (M5). Lève `MigrationRefusee` si le projet est illisible (M0).
    P5 : la migration des tableaux sans en-tête s'applique aussi aux projets déjà en `poc-2`.
    """
    _lisible(projet)
    sortie = copy.deepcopy(projet)
    if projet["schemaVersion"] == VERSION:
        changes = [c for diapo in sortie["slides"] for el in diapo["elements"] for c in _sans_entete(el, diapo.get("slideId"))]
        return sortie, {"from": VERSION, "to": VERSION, "changes": changes}
    changes = [{"slideId": None, "elementId": None, "path": "schemaVersion", "action": "version",
                "before": projet["schemaVersion"], "after": VERSION}]
    sortie["schemaVersion"] = VERSION
    for diapo in sortie["slides"]:
        if "background" in diapo and not couleur_valide(diapo["background"]):
            changes.append(_changement(diapo.get("slideId"), None, "background", "replaced", RAISON_COULEUR,
                                       before=diapo["background"], after=None))
            diapo["background"] = None
        for el in diapo["elements"]:
            changes.extend(_migrer_element(el, diapo.get("slideId")))
            changes.extend(_sans_entete(el, diapo.get("slideId")))
    return sortie, {"from": projet["schemaVersion"], "to": VERSION, "changes": changes}


# -- règles de validation : petites briques (chacune signale ses écarts par `err`) -------------------

def _feuille(test, message):
    def regle(v, chemin, err):
        if v is not None and not test(v):
            err(f"{chemin} : {message}")
    return regle


def _requis(regle, message="valeur obligatoire"):
    def r(v, chemin, err):
        if v is None:
            err(f"{chemin} : {message}")
        else:
            regle(v, chemin, err)
    return r


def _objet(spec: dict, obligatoires=()):
    """Objet aux clés connues (clé inconnue refusée, § 1.5) ; `null` = absent."""
    def regle(v, chemin, err):
        if v is None:
            return
        if not isinstance(v, dict):
            err(f"{chemin} : objet attendu")
            return
        for cle in v:
            if cle not in spec:
                err(f"{chemin} : clé inconnue « {cle} »")
        for cle in obligatoires:
            if cle not in v:
                err(f"{chemin}.{cle} : {cle} obligatoire")
        for cle, sous in spec.items():
            if cle in v:
                sous(v[cle], f"{chemin}.{cle}", err)
    return regle


def _index(cles: list, regle, quoi: str):
    """Objet indexé par des clés existantes (`rowKey`, `columnKey`) : une clé orpheline est une erreur (§ 6.3)."""
    def r(v, chemin, err):
        if v is None:
            return
        if not isinstance(v, dict):
            err(f"{chemin} : objet attendu")
            return
        for cle, valeur in v.items():
            if cle not in cles:
                err(f"{chemin} : clé inconnue « {cle} » ({quoi} inexistant)")
            if valeur is None:   # une entrée existe pour porter un style : objet attendu (comme contrats.js)
                err(f"{chemin}.{cle} : objet attendu")
            regle(valeur, f"{chemin}.{cle}", err)
    return r


def _aucune(v, chemin, err):
    """Valeur sans contrôle propre (couleurs : G3 sur tout l'élément)."""


def _borne(mini, maxi, unite=""):
    return _feuille(lambda v: _nombre(v, mini, maxi), f"valeur de {mini} à {maxi}{unite} attendue")


def _entier_borne(mini, maxi):
    return _feuille(lambda v: _entier(v, mini, maxi), f"entier de {mini} à {maxi} attendu")


def _parmi(valeurs, message=None):
    return _feuille(lambda v: isinstance(v, str) and v in valeurs, message or " | ".join(valeurs) + " attendu")


def _chaine(maxi):
    return _feuille(lambda v: isinstance(v, str) and len(v) <= maxi, f"chaîne de {maxi} caractères au plus attendue")


def _nombre_ou_nul(v, chemin, err):
    if v is not None and not _nombre(v):
        err(f"{chemin} : nombre ou null attendu")


_BOOL = _feuille(lambda v: isinstance(v, bool), "booléen attendu")
_POLICE = _feuille(_police, 'police invalide (1 à 64 caractères, sans " \\ < > { } ;)')
_TAILLE = _borne(1, 4000, " pt")   # P8-10C : jusqu'à 2 pt (contrats.js LIMITS.fontSizePtMin) ; avant : 4
_FORMAT = _objet({"kind": _requis(_parmi(FORMATS, "format inconnu")), "decimals": _requis(_entier_borne(0, 6)),
                  "percentBasis": _parmi(("fraction",), "percentBasis fraction attendu"),
                  # P7-20 (D3) : format DÉDUIT (import, saisie) : les décimales suivent la saisie ; absent = format choisi
                  "auto": _BOOL,
                  "currency": _feuille(lambda v: isinstance(v, str) and DEVISE.fullmatch(v),
                                       "code ISO 4217 en majuscules attendu")},
                 obligatoires=("kind", "decimals", "currency"))

# texte (§ 4, § 5)
_STYLE_PASSAGE = _objet({"fontFamily": _POLICE, "fontSizePt": _feuille(lambda v: _nombre(v, 1, 4000), "taille hors bornes (1 à 4 000 pt)"),
                         "bold": _BOOL, "italic": _BOOL, "underline": _BOOL, "strike": _BOOL,
                         "color": _aucune, "highlightColor": _aucune,
                         "baseline": _parmi(("super", "sub"), "super ou sub attendu"),
                         # contrat v1.4 (T05.6) : espacement des caractères et ombre, facultatifs
                         "letterSpacingPt": _feuille(lambda v: _nombre(v, -10, 50), "espacement des caractères hors bornes (-10 à 50 pt)"),
                         "shadow": _BOOL})
_PUCE = _objet({"type": _aucune, "font": _POLICE, "color": _aucune, "sizeRatio": _borne(0.25, 4),
                "char": _feuille(lambda v: isinstance(v, str) and len(v) == 1, "un seul caractère attendu")})
_NUMERO = _objet({"type": _aucune, "format": _parmi(NUMEROTATIONS, "format de numérotation inconnu"),
                  "start": _entier_borne(1, 9999)})
_RETRAIT = _objet({"leftPt": _requis(_borne(0, 800, " pt")), "firstLinePt": _requis(_borne(-400, 400, " pt"))},
                  obligatoires=("leftPt", "firstLinePt"))


def _interligne(v, chemin, err):
    bornes = {"multiple": (0.5, 5), "exact": (1, 400)}
    if v is None:
        return
    mode = v.get("mode") if isinstance(v, dict) else None
    if not (isinstance(v, dict) and set(v) == {"mode", "value"} and isinstance(mode, str) and mode in bornes
            and _nombre(v["value"], *bornes[mode])):
        err(f"{chemin} : lineSpacing attendu : {{ mode multiple 0,5 à 5 | exact 1 à 400 pt, value }}")


def _liste(v, chemin, err):
    if v is None:
        return
    if not isinstance(v, dict) or v.get("type") not in ("bullet", "number"):
        err(f"{chemin}.type : list.type doit valoir bullet ou number")
        return
    (_PUCE if v["type"] == "bullet" else _NUMERO)(v, chemin, err)


_PARAGRAPHE = {"runs": _aucune, "level": _aucune, "list": _aucune,
               "align": _parmi(("left", "center", "right", "justify"), "alignement inconnu"),
               "indent": _RETRAIT, "spaceBeforePt": _borne(0, 200, " pt"), "spaceAfterPt": _borne(0, 200, " pt"),
               "lineSpacing": _interligne}


def _valeurs(spec: dict):
    """Comme `_objet`, mais une clé inconnue reste tolérée : seules les valeurs des clés connues sont contrôlées."""
    def regle(v, chemin, err):
        if v is None:
            return
        if not isinstance(v, dict):
            err(f"{chemin} : objet attendu")
            return
        for cle, sous in spec.items():
            if cle in v:
                sous(v[cle], f"{chemin}.{cle}", err)
    return regle


# P9-03 : bordure du cadre d'une zone de texte ou d'un graphique (style.frameBorder, facultatif, absent = aucune).
# Clés toutes obligatoires quand l'objet est présent ; enabled false garde les réglages (ON/OFF sans perte) ;
# color contrôlée par G3. Mêmes règles que contrats.js (validateFrameBorder).
COTES_CADRE = ("top", "right", "bottom", "left")
_CADRE = _objet({"enabled": _requis(_BOOL),
                 "sides": _requis(_objet({c: _requis(_BOOL) for c in COTES_CADRE}, obligatoires=COTES_CADRE)),
                 "widthPt": _requis(_feuille(lambda v: _nombre(v, 0, 6) and v > 0, "épaisseur de plus de 0 à 6 pt attendue")),
                 "dash": _requis(_parmi(("solid", "dashed", "dotted"), "solid, dashed ou dotted attendu")),
                 "color": _requis(_aucune, "couleur #RRGGBB obligatoire")},
                obligatoires=("enabled", "sides", "widthPt", "dash", "color"))


# style de zone d'un texte (§ 4.1, v1.4) : valeurs contrôlées comme dans contrats.js ; une clé inconnue n'est pas
# refusée (elle ne l'était pas avant v1.4 : un projet ancien qui en porterait une resterait enregistrable)
_STYLE_ZONE_TEXTE = _valeurs({"fontFamily": _POLICE, "fontSizePt": _feuille(lambda v: _nombre(v, 1, 4000), "taille hors bornes (1 à 4 000 pt)"),
                              "bold": _BOOL, "italic": _BOOL, "underline": _BOOL,
                              "align": _parmi(("left", "center", "right", "justify"), "left, center, right ou justify attendu"),
                              "verticalAlign": _parmi(("top", "middle", "bottom"), "top, middle ou bottom attendu"),
                              "textDirection": _parmi(("horizontal", "rotate90", "rotate270", "stacked"),
                                                      "horizontal, rotate90, rotate270 ou stacked attendu"),
                              "frameBorder": _CADRE,
                              "textMarginsPt": _objet({k:_requis(_borne(0,5000,' pt')) for k in ('left','right','top','bottom')},
                                                      obligatoires=('left','right','top','bottom'))})


# -- Phase 6 (P6-17 à P6-19) : champs dynamiques des textes -------------------------------------------------
# Extension additive (à faire valider) : validée à l'identique par contrats.js (validateTextField). Champ numérique :
# valeur brute (nombre ou null) + format d'affichage (thousands, plusSign, suffix facultatifs), liaison DataLoader
# facultative portant sa règle de date. Champ Date interne : valeur AAAA-MM-JJ calculée par sa dateRule, sans liaison.
CLES_CHAMP = ("value", "format", "bindingId", "fieldId", "dateRule")
CLES_FORMAT_CHAMP = ("kind", "decimals", "currency", "thousands", "plusSign", "suffix", "percentBasis")
GENRES_CHAMP = ("number", "percent", "currency", "bps")
MOTIFS_DATE_CHAMP = ("dd/mm/yyyy", "dd/mm/yy", "yyyy-mm-dd", "d mmm yyyy", "d mmmm yyyy", "dddd d mmmm yyyy", "mmmm yyyy", "mmm yyyy", "mm/yyyy", "yyyy")
REGLES_DATE_CHAMP = {"report": ("kind",), "ytd": ("kind",), "fixed": ("kind", "date"), "offset": ("kind", "n", "unit"),
                     "calendar": ("kind", "direction")}
UNITES_DATE_CHAMP = ("days", "months", "years")
UNITES_CALENDRIER = ("days", "weeks", "months", "years")
DIRECTIONS_CALENDRIER = ("past", "present", "future")
N_MAX_DATE_CHAMP = 10000
SUFFIXE_MAX = 16
ID_CHAMP = re.compile(r"[A-Za-z0-9_-]{1,64}")
JOUR_CHAMP = re.compile(r"(19|20|21)[0-9]{2}-[0-9]{2}-[0-9]{2}")


def _jour_champ(v) -> bool:
    if not isinstance(v, str) or not JOUR_CHAMP.fullmatch(v):
        return False
    try:
        date.fromisoformat(v)
    except ValueError:
        return False
    return True


def _suffixe(v) -> bool:
    return (isinstance(v, str) and 1 <= len(v) <= SUFFIXE_MAX and v.strip() == v
            and all(ord(c) >= 32 and ord(c) != 127 and c not in "<>" for c in v))


def _regle_champ(regle, cr: str, err) -> None:
    if not isinstance(regle, dict) or regle.get("kind") not in REGLES_DATE_CHAMP:
        err(f"{cr} : dateRule du champ Date : report, offset, ytd, fixed ou calendar attendu")
        return
    genre = regle["kind"]
    if genre == "calendar":
        direction = regle.get("direction")
        attendues = {"kind", "direction"} if direction == "present" else {"kind", "direction", "n", "unit"}
        if direction not in DIRECTIONS_CALENDRIER:
            err(f"{cr} : dateRule.direction : past, present ou future attendu")
        elif set(regle) != attendues:
            err(f"{cr} : dateRule calendar attend exactement {', '.join(sorted(attendues))}")
        elif direction != "present" and not (isinstance(n := regle.get("n"), (int, float)) and not isinstance(n, bool)
                                              and float(n).is_integer() and 1 <= n <= N_MAX_DATE_CHAMP):
            err(f"{cr} : dateRule.n : entier de 1 à {N_MAX_DATE_CHAMP} attendu")
        elif direction != "present" and regle.get("unit") not in UNITES_CALENDRIER:
            err(f"{cr} : dateRule.unit : days, weeks, months ou years attendu")
        return
    attendues = set(REGLES_DATE_CHAMP[genre]) | ({"reference"} if genre != "fixed" and "reference" in regle else set())
    n = regle.get("n")
    if set(regle) != attendues:
        err(f"{cr} : dateRule « {genre} » attend exactement {', '.join(REGLES_DATE_CHAMP[genre])}"
            f"{'' if genre == 'fixed' else ' (+ reference facultative)'}")
    elif "reference" in regle and not _jour_champ(regle["reference"]):
        err(f"{cr} : dateRule.reference : date AAAA-MM-JJ attendue")
    elif genre == "fixed" and not _jour_champ(regle["date"]):
        err(f"{cr} : dateRule.date : date AAAA-MM-JJ attendue")
    elif genre == "offset" and not (isinstance(n, (int, float)) and not isinstance(n, bool) and math.isfinite(n)
                                    and float(n).is_integer() and 0 <= n <= N_MAX_DATE_CHAMP):
        err(f"{cr} : dateRule.n : entier de 0 à {N_MAX_DATE_CHAMP} attendu")
    elif genre == "offset" and regle["unit"] not in UNITES_DATE_CHAMP:
        err(f"{cr} : dateRule.unit : days, months ou years attendu")


def _champ_texte(f, cr: str, err, vus: set) -> None:
    if not isinstance(f, dict):
        err(f"{cr}.field : objet attendu")
        return
    inconnues = set(f) - set(CLES_CHAMP)
    if inconnues:
        err(f"{cr}.field : clé(s) inconnue(s) {', '.join(sorted(map(str, inconnues)))}")
        return
    if not {"value", "format", "bindingId"} <= set(f):
        err(f"{cr}.field : value, format et bindingId requis")
        return
    if "fieldId" in f:
        if not isinstance(f["fieldId"], str) or not ID_CHAMP.fullmatch(f["fieldId"]):
            err(f"{cr}.field.fieldId : 1 à 64 caractères A-Z, a-z, 0-9, _ ou - attendus")
        elif f["fieldId"] in vus:
            err(f"{cr}.field.fieldId : « {f['fieldId']} » déjà utilisé dans cette zone")
        else:
            vus.add(f["fieldId"])
    if f["bindingId"] is not None and not (isinstance(f["bindingId"], str) and f["bindingId"]):
        err(f"{cr}.field.bindingId : chaîne non vide ou null attendu")
    fmt = f["format"]
    if not isinstance(fmt, dict):
        err(f"{cr}.field.format : objet attendu")
        return
    if fmt.get("kind") == "date":
        if set(fmt) != {"kind", "decimals", "currency", "pattern"}:
            err(f"{cr}.field.format : champ Date : kind, decimals, currency et pattern attendus")
        elif isinstance(fmt["decimals"], bool) or fmt["decimals"] != 0 or fmt["currency"] is not None:
            err(f"{cr}.field.format : champ Date : decimals 0 et currency null attendus")
        elif fmt["pattern"] not in MOTIFS_DATE_CHAMP:
            err(f"{cr}.field.format : format de date inconnu")
        if f["value"] is not None and not _jour_champ(f["value"]):
            err(f"{cr}.field.value : champ Date : valeur AAAA-MM-JJ ou null attendue")
        if f["bindingId"] is not None:
            err(f"{cr}.field : un champ Date interne ne porte pas de liaison")
        if "dateRule" not in f:
            err(f"{cr}.field : dateRule requise pour un champ Date")
        else:
            _regle_champ(f["dateRule"], cr + ".field", err)
        return
    if "dateRule" in f:
        err(f"{cr}.field : dateRule réservée aux champs Date (la règle d'une valeur DataLoader est sur sa liaison)")
    if f["value"] is not None and not _nombre(f["value"], -9007199254740991, 9007199254740991):
        err(f"{cr}.field.value : nombre fini de magnitude maximale 9007199254740991 ou null attendu")
    if set(fmt) - set(CLES_FORMAT_CHAMP) or not {"kind", "decimals", "currency"} <= set(fmt):
        err(f"{cr}.field.format : format numérique complet attendu")
        return
    _FORMAT({k: fmt[k] for k in ("kind", "decimals", "currency")}, cr + ".field.format", err)
    if 'percentBasis' in fmt and (fmt['percentBasis'] != 'fraction' or fmt.get('kind') != 'percent'):
        err(f"{cr}.field.format : percentBasis fraction réservé au pourcentage")
    if fmt.get("kind") not in GENRES_CHAMP or (fmt.get("kind") == "currency" and not fmt.get("currency")):
        err(f"{cr}.field.format : format numérique attendu, devise requise pour currency")
    for cle in ("thousands", "plusSign"):
        if fmt.get(cle) is not None and not isinstance(fmt[cle], bool):
            err(f"{cr}.field.format.{cle} : booléen attendu")
    if "suffix" in fmt and not _suffixe(fmt["suffix"]):
        err(f"{cr}.field.format.suffix : 1 à {SUFFIXE_MAX} caractères imprimables, sans espace aux bords ni < >")



def _controler_texte(contenu: dict, err) -> None:
    paras = contenu.get("paragraphs")
    if not isinstance(paras, list):
        err("content.paragraphs obligatoire (tableau de paragraphes)")
        return
    if not 1 <= len(paras) <= MAX_PARAGRAPHES:
        err(f"content.paragraphs : de 1 à {MAX_PARAGRAPHES} paragraphes")
    lisible, total = True, 0
    ids_champs: set = set()   # Phase 6 : fieldId unique dans la zone
    for i, p in enumerate(paras):
        chemin = f"content.paragraphs[{i}]"
        if not isinstance(p, dict):
            err(f"{chemin} : paragraphe non objet")
            lisible = False
            continue
        _objet(_PARAGRAPHE)(p, chemin, err)
        if not _entier(p.get("level"), 0, 8):
            err(f"{chemin}.level : niveau hors bornes (0 à 8)")
        if "list" not in p:
            err(f"{chemin}.list : list obligatoire (null ou objet)")
        _liste(p.get("list"), f"{chemin}.list", err)
        passages = p.get("runs")
        if not isinstance(passages, list) or not 1 <= len(passages) <= MAX_PASSAGES:
            err(f"{chemin}.runs : passages attendus (1 à {MAX_PASSAGES})")
            lisible = False
            continue
        for j, r in enumerate(passages):
            cr = f"{chemin}.runs[{j}]"
            if not isinstance(r, dict) or not isinstance(r.get("text"), str) or not isinstance(r.get("style"), dict):
                err(f"{cr} : passage {{ text, style }} attendu")
                lisible = False
                continue
            _objet({"text": _aucune, "style": _STYLE_PASSAGE, "field": _aucune})(r, cr, err)
            if 'field' in r:
                if r['text'] != '\uFFFC':
                    err(f'{cr} : champ numérique sur caractère objet U+FFFC attendu')
                _champ_texte(r['field'], cr, err, ids_champs)
            if "\r" in r["text"]:
                err(f"{cr}.text : retour chariot interdit")
            if r["text"] == "" and len(passages) > 1:
                err(f"{cr}.text : passage vide interdit dans un paragraphe de plusieurs passages")
            total += len(r["text"])
    if total > MAX_CARACTERES:
        err(f"content : plus de {MAX_CARACTERES} caractères ({total})")
    if not isinstance(contenu.get("text"), str):
        err("content.text (projection des paragraphes) manquant")
    elif lisible and contenu["text"] != vers_texte(paras):
        # E1 : jamais réécrit par le serveur ; la saisie est signalée, pas perdue
        err("content.text ne correspond pas aux paragraphes (projection attendue)")


# tableaux (§ 6)
_DASH = _parmi(("solid", "dashed", "dotted"), "solid, dashed ou dotted attendu")
_COTE = _objet({"widthPt": _requis(_borne(0, 6, " pt")), "dash": _requis(_DASH), "color": _aucune},
               obligatoires=("widthPt", "dash", "color"))
# P7-20 (D1) : marges intérieures d'une cellule en pt (comme marT/marR/marB/marL de PowerPoint), les quatre côtés requis
_MARGES = _objet({c: _requis(_borne(0, 100, " pt")) for c in ("top", "right", "bottom", "left")},
                 obligatoires=("top", "right", "bottom", "left"))
_CLES_STYLE_CELLULE = {"background": _aucune, "color": _aucune, "bold": _BOOL, "italic": _BOOL, "underline": _BOOL,
                         "fontSizePt": _TAILLE, "align": _parmi(("left", "center", "right"), "left, center ou right attendu"),
                         "verticalAlign": _parmi(("top", "middle", "bottom"), "top, middle ou bottom attendu"),
                         "borders": _objet({"top": _COTE, "right": _COTE, "bottom": _COTE, "left": _COTE}),
                         "fontFamily": _POLICE,   # contrat v1.3 : police par cellule (même règle qu'un passage de texte)
                         "paddingPt": _MARGES,   # P7-20 (D1) : marges propres à la cellule (priment sur style.cellPaddingPt)
                         "highlightColor": _aucune,   # P10-17 : surlignage du TEXTE de la cellule (facultatif ; couleur : G3), jamais le fond
                         "wrap": _BOOL}   # P7-20 : clé HISTORIQUE, acceptée pour la compatibilité, sans effet (renvoi automatique de toute cellule)
_STYLE_CELLULE = _objet(_CLES_STYLE_CELLULE)   # en-tête (headerCellStyles) : pas de format
# P12-27 : unité d'AFFICHAGE (k, M, Md ; absente = ×1) — formats de cellule de tableau seulement (miroir de contrats.js › validateFormatObject)
UNITES_AFFICHAGE = ("k", "M", "Md")


def _format_cellule(v, chemin, err):
    _FORMAT({k: x for k, x in v.items() if k != "displayUnit"} if isinstance(v, dict) else v, chemin, err)
    if isinstance(v, dict) and "displayUnit" in v and (v["displayUnit"] not in UNITES_AFFICHAGE or v.get("kind") not in ("number", "currency")):
        err(f"{chemin} : displayUnit k, M ou Md attendu, réservé aux formats Nombre et Devise")


_PERCENT_RESTORE = _objet({"format": _requis(_format_cellule, "format précédent requis"),
                          "source": _requis(_parmi(("cell", "column", "null")))}, obligatoires=("format", "source"))
_STYLE_CELLULE_CORPS = _objet({**_CLES_STYLE_CELLULE, "format": _format_cellule, "percentRestore": _PERCENT_RESTORE})
_STYLE_LIGNE = _objet({"background": _aucune, "color": _aucune, "bold": _BOOL, "heightPt": _borne(4, 400, " pt"),
                       # P8-10 (D2) : hauteur proportionnelle exacte (table-structure.js › resizeFrame), facultative
                       "heightRefPt": _borne(0.0001, 1000000, " pt")})
_BORDURE = _objet({"widthPt": _borne(0, 6, " pt"), "dash": _DASH,
                   "inner": _parmi(("none", "horizontal", "all"), "none, horizontal ou all attendu"), "outer": _BOOL})

# formes (T05.23) : contour en tirets / pointillés et transparence du contour, clés facultatives (absent ou null =
# continu, opaque) ; les autres clés du style d'une forme restent sans contrôle propre (G3 pour les couleurs)
_CONTOUR_FORME = {"strokeDash": _DASH, "strokeOpacity": _feuille(lambda v: _nombre(v, 0, 1), "nombre de 0 à 1 attendu")}
# T05.22 : style du texte d'une forme (mêmes règles qu'une zone de texte) et pointes de flèche d'un connecteur
_TEXTE_FORME = {"fontFamily": _POLICE, "fontSizePt": _TAILLE, "bold": _BOOL, "italic": _BOOL, "underline": _BOOL,
                "align": _parmi(("left", "center", "right", "justify"), "alignement inconnu"),
                "verticalAlign": _parmi(("top", "middle", "bottom"), "top, middle ou bottom attendu"),
                "arrowStart": _parmi(POINTES, "none ou triangle attendu"), "arrowEnd": _parmi(POINTES, "none ou triangle attendu")}


def _forme_trait(el) -> bool:
    return isinstance(el, dict) and el.get("kind") == "shape" and isinstance(el.get("content"), dict) \
        and el["content"].get("shapeType") in FORMES_TRAIT


def _est_connecteur(el) -> bool:
    return isinstance(el, dict) and el.get("kind") == "shape" and isinstance(el.get("content"), dict) \
        and el["content"].get("shapeType") == "connector"


def _controler_connecteur(el: dict, k, err) -> None:
    """{ route, start, end } ; extrémité { elementId, site, exit, x, y } : attachée ou libre (elementId, site, exit null)."""
    if (el.get("layout") or {}).get("rotation"):
        err("layout.rotation : un connecteur ne pivote pas (0 attendu)")
    if not isinstance(k, dict):
        err("content.connector : objet obligatoire")
        return
    for cle in k:
        if cle not in ("route", "start", "end"):
            err(f"content.connector : clé inconnue « {cle} »")
    if k.get("route") not in ROUTES:
        err("content.connector.route : straight, elbow ou curved attendue")
    for cote in ("start", "end"):
        e, chemin = k.get(cote), f"content.connector.{cote}"
        if not isinstance(e, dict):
            err(f"{chemin} : objet attendu")
            continue
        for cle in e:
            if cle not in CLES_EXTREMITE:
                err(f"{chemin} : clé inconnue « {cle} »")
        for cle in CLES_EXTREMITE:
            if cle not in e:
                err(f"{chemin}.{cle} : obligatoire")
        if not (_nombre(e.get("x"), 0, 1) and _nombre(e.get("y"), 0, 1)):
            err(f"{chemin} : x et y de 0 à 1 attendus (fraction du cadre du connecteur)")
        ident = e.get("elementId")
        if ident is None:
            if e.get("site") is not None or e.get("exit") is not None:
                err(f"{chemin} : extrémité libre : site et exit null attendus")
        elif not isinstance(ident, str) or not ident:
            err(f"{chemin}.elementId : chaîne ou null attendue")
        else:
            if e.get("site") not in SITES:
                err(f"{chemin}.site : top, right, bottom ou left attendu")
            if e.get("exit") not in SITES:
                err(f"{chemin}.exit : top, right, bottom ou left attendu")
            if ident == el.get("elementId"):
                err(f"{chemin} : un connecteur ne s'attache pas à lui-même")


def _restore_stroke(el: dict, err) -> None:
    """P9 clôture (D6) : style.restoreStroke = couleur de contour mémorisée par « Sans contour » (Q3). Facultative ;
    présente : chaîne #RRGGBB seulement (ni null, ni objet, ni tableau, ni nombre, ni booléen), sur une forme pleine
    (pas une ligne ni un connecteur) dont le contour est désactivé (stroke null). Même règle que contrats.js."""
    style = el.get("style") if isinstance(el.get("style"), dict) else {}
    if "restoreStroke" not in style:
        return
    v = style["restoreStroke"]
    if not (isinstance(v, str) and HEX.fullmatch(v)):
        err(f"style.restoreStroke : couleur #RRGGBB attendue (reçu {v!r:.40})")
    if el.get("kind") != "shape" or (el.get("content") or {}).get("shapeType") in FORMES_TRAIT:
        err("style.restoreStroke : réservé aux formes pleines (contour mémorisé)")
    elif style.get("stroke") is not None:
        err("style.restoreStroke : contour mémorisé seulement quand le contour est désactivé (stroke null)")


def _controler_forme(el: dict, err) -> None:
    contenu, style = el["content"], el.get("style") or {}
    for cle, regle in {**_CONTOUR_FORME, **_TEXTE_FORME}.items():
        if cle in style:
            regle(style[cle], f"style.{cle}", err)
    genre = contenu.get("shapeType")
    if genre not in TYPES_FORME:
        err(f"content.shapeType : type de forme inconnu ({genre!r:.40})")
        return
    for cle in contenu:
        if cle not in ("shapeType", "text", "paragraphs", "connector", "paths"):
            err(f"content : clé inconnue « {cle} »")
    if genre == 'freeform':
        from .geometries_libres import valide
        if not valide(contenu.get('paths')):err('content.paths : geometrie libre invalide')
    elif 'paths' in contenu:
        err('content.paths : reserve aux formes libres')
    if "text" in contenu or "paragraphs" in contenu:
        if genre in FORMES_TRAIT:
            err("content : une ligne ou un connecteur ne porte pas de texte")
        else:
            _controler_texte(contenu, err)   # T05.22 : même modèle et mêmes règles qu'une zone de texte
    for cle in ("arrowStart", "arrowEnd"):
        if genre != "connector" and style.get(cle) not in (None, "none"):
            err(f"style.{cle} : réservé au connecteur")
    if genre == "connector":
        _controler_connecteur(el, contenu.get("connector"), err)
    elif "connector" in contenu:
        err("content.connector : réservé au connecteur")


def erreurs_connecteurs(diapo: dict, err) -> None:
    """T05.22 : une extrémité attachée désigne un objet de la MÊME slide, ni ligne ni connecteur (aucune référence orpheline)."""
    elements = [e for e in diapo.get("elements") or [] if isinstance(e, dict)]
    par_id = {e["elementId"]: e for e in elements if isinstance(e.get("elementId"), str)}
    for el in elements:
        k = el["content"].get("connector") if _est_connecteur(el) else None
        for cote in ("start", "end") if isinstance(k, dict) else ():
            ident = k[cote].get("elementId") if isinstance(k.get(cote), dict) else None
            if not isinstance(ident, str):
                continue
            ou = f"{diapo.get('slideId')}/{el.get('elementId')}"
            if ident not in par_id:
                err(f"{ou} : connecteur attaché à {ident}, absent de cette slide (référence orpheline).")
            elif _forme_trait(par_id[ident]):
                err(f"{ou} : un connecteur s'attache à un objet, pas à une ligne ni à un connecteur ({ident}).")


def relier_copies(elements: list, correspondance: dict) -> None:
    """T05.22 : connecteurs d'éléments copiés (anciens → nouveaux identifiants) ; une extrémité vers un objet absent de la
    copie est détachée à la même place (jamais de référence orpheline)."""
    for el in elements:
        k = el["content"].get("connector") if _est_connecteur(el) else None
        for cote in ("start", "end") if isinstance(k, dict) else ():
            e = k.get(cote)
            if isinstance(e, dict) and isinstance(e.get("elementId"), str):
                if e["elementId"] in correspondance:
                    e["elementId"] = correspondance[e["elementId"]]
                else:
                    e.update(elementId=None, site=None, exit=None)


def _controler_fusions(fusions, lignes: list, colonnes: list, err) -> None:
    if fusions is None:
        return
    if not isinstance(fusions, list):
        err("content.merges doit être un tableau")
        return
    rang_ligne = {r.get("rowKey"): i for i, r in enumerate(lignes) if isinstance(r.get("rowKey"), str)}
    rang_colonne = {c: i for i, c in enumerate(colonnes) if isinstance(c, str)}
    occupees = set()
    for i, f in enumerate(fusions):
        chemin = f"content.merges[{i}]"
        if not (isinstance(f, dict) and set(f) == {"rowKey", "columnKey", "rowSpan", "colSpan"}
                and isinstance(f["rowKey"], str) and isinstance(f["columnKey"], str)
                and _entier(f["rowSpan"], 1, 10_000) and _entier(f["colSpan"], 1, 10_000)):
            err(f"{chemin} : fusion {{ rowKey, columnKey, rowSpan ≥ 1, colSpan ≥ 1 }} attendue")
            continue
        if f["rowSpan"] == 1 and f["colSpan"] == 1:
            err(f"{chemin} : rowSpan et colSpan valent 1 (l'un au moins > 1)")
            continue
        if f["rowKey"] not in rang_ligne or f["columnKey"] not in rang_colonne:
            err(f"{chemin} : cellule d'origine inconnue ({f['rowKey']}/{f['columnKey']})")
            continue
        l0, c0, nl, nc = rang_ligne[f["rowKey"]], rang_colonne[f["columnKey"]], int(f["rowSpan"]), int(f["colSpan"])
        if l0 + nl > len(lignes) or c0 + nc > len(colonnes):
            err(f"{chemin} : la fusion sort du tableau")
            continue
        zone = {(l, c) for l in range(l0, l0 + nl) for c in range(c0, c0 + nc)}
        if zone & occupees:
            err(f"{chemin} : la fusion chevauche une autre fusion")
        occupees |= zone
        for l, c in sorted(zone - {(l0, c0)}):
            cellules = lignes[l].get("cells")
            cellule = cellules.get(colonnes[c]) if isinstance(cellules, dict) else None
            if isinstance(cellule, dict) and (cellule.get("value") not in ("", None) or cellule.get("bindingId") is not None):
                err(f"{chemin} : cellule couverte {lignes[l].get('rowKey')}/{colonnes[c]} non vide ou reliée")


def _controler_tri(tri, err) -> None:
    """P10-18 : content.sort facultatif (absent = aucun tri ; projets anciens inchangés), même règle que contrats.js."""
    if tri is None:
        return
    if not isinstance(tri, dict) or set(tri) - {"originalOrder", "last", "auto", "headerRows"}:
        err("content.sort : objet { originalOrder, last, auto, headerRows } attendu")
        return
    for cle in ("originalOrder", "headerRows"):   # D1 : headerRows = lignes d'en-tête déclarées (fixes au tri)
        ordre = tri.get(cle)
        if ordre is None:
            continue
        if not (isinstance(ordre, list) and len(ordre) <= 10_000 and all(isinstance(k, str) and k for k in ordre)):
            err(f"content.sort.{cle} : liste de rowKey attendue")
        elif len(set(ordre)) != len(ordre):
            err(f"content.sort.{cle} : rowKey en double")
    for cle in ("last", "auto"):
        regle = tri.get(cle)
        if regle is None:
            continue
        if not (isinstance(regle, dict) and set(regle) == {"columnKey", "direction"}
                and isinstance(regle["columnKey"], str) and regle["columnKey"] and regle["direction"] in ("asc", "desc")):
            err(f"content.sort.{cle} : {{ columnKey, direction asc|desc }} ou null attendu")


def _controler_tableau(contenu: dict, style: dict, err) -> None:
    for cle in ("bodyBackground", "bodyBandBackground"):
        if not couleur_valide(style.get(cle)):
            err(f"style.{cle} : couleur #RRGGBB ou null attendue")
    colonnes = [c.get("columnKey") for c in contenu.get("columns") or [] if isinstance(c, dict)]
    lignes = [r for r in contenu.get("rows") or [] if isinstance(r, dict)]
    cles_lignes = [r.get("rowKey") for r in lignes]
    _controler_fusions(contenu.get("merges"), lignes, colonnes, err)
    _controler_tri(contenu.get("sort"), err)   # P10-18
    _BOOL(style.get("headerBold"), "style.headerBold", err)
    _MARGES(style.get("cellPaddingPt"), "style.cellPaddingPt", err)   # P7-20 (D1) : marges et ancrage par défaut du tableau
    _parmi(("top", "middle", "bottom"), "top, middle ou bottom attendu")(style.get("verticalAlign"), "style.verticalAlign", err)
    _BORDURE(style.get("border"), "style.border", err)
    _index(cles_lignes, _STYLE_LIGNE, "rowKey")(style.get("rowStyles"), "style.rowStyles", err)
    _index(cles_lignes, _index(colonnes, _STYLE_CELLULE_CORPS, "columnKey"), "rowKey")(style.get("cellStyles"), "style.cellStyles", err)
    _index(colonnes, _STYLE_CELLULE, "columnKey")(style.get("headerCellStyles"), "style.headerCellStyles", err)
    from . import mise_en_forme_conditionnelle as _mfc   # P11-10 : règles conditionnelles (même contrôle que conditional-format.js)
    _mfc.valider(style.get("conditionalRules"), err)


# graphiques (§ 7)
def _etiquettes(globales: bool):
    spec = {"show": _BOOL,   # globales : clé obligatoire, null toléré (= false), comme contrats.js
            "position": _parmi(POSITIONS_ETIQUETTE, "position inconnue"),
            "content": _parmi(CONTENUS_ETIQUETTE, "contenu d'étiquette inconnu"),
            "format": _FORMAT, "fontSizePt": _TAILLE, "color": _aucune, "lastPointOnly": _BOOL,
            "highlightColor": _aucune}   # P10-17 : surlignage des étiquettes (facultatif ; couleur : G3)
    if globales:   # P10-08 D1 : interrupteur général OFF (facultatif, réglage général seulement), comme contrats.js
        spec["hideAll"] = _BOOL
    return _objet(spec, obligatoires=("show",) if globales else ())


_ETIQUETTES, _ETIQUETTES_SERIE = _etiquettes(True), _etiquettes(False)
# P11-29 : trait d'un axe { show, color, widthPt, dash } facultatifs — parité contrats.js › validateAxisLine
_LIGNE_AXE = _objet({"show": _BOOL, "color": _feuille(lambda v: isinstance(v, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", v), "#RRGGBB ou null attendue"),
                     "widthPt": _feuille(lambda v: _nombre(v) and not isinstance(v, bool) and 0.25 <= v <= 6, "de 0,25 à 6 pt attendu"),
                     "dash": _parmi(("solid", "dash", "dot"), "solid, dash, dot ou null attendu")})
_AXE_Y2 = _objet({"show": _requis(_BOOL), "title": _chaine(160), "min": _nombre_ou_nul, "max": _nombre_ou_nul,
                  "format": _requis(_FORMAT, "format obligatoire"), "line": _LIGNE_AXE}, obligatoires=("show", "format"))
_PART = _objet({"sliceKey": _requis(_feuille(lambda v: isinstance(v, str) and CLE_LOCALE.fullmatch(v), "clé [A-Za-z0-9_-]{1,64} attendue")),
                "label": _requis(_chaine(120)),
                "value": _feuille(lambda v: _nombre(v, 0), "valeur positive ou nulle attendue"),
                "bindingId": _feuille(lambda v: isinstance(v, str), "chaîne ou null attendue")},
               obligatoires=("sliceKey", "label", "value", "bindingId"))
_STYLE_PART = _objet({"color": _requis(_aucune, "couleur #RRGGBB obligatoire (non nulle)")}, obligatoires=("color",))
_SOURCE_X = _objet({"bindingId": _feuille(lambda v: isinstance(v, str), "chaîne ou null attendue"),
                    "label": _requis(_chaine(120), "xSource.label attendu")}, obligatoires=("bindingId", "label"))


def _min_max(axe, chemin: str, err) -> None:
    if isinstance(axe, dict):
        _nombre_ou_nul(axe.get("min"), f"{chemin}.min", err)
        _nombre_ou_nul(axe.get("max"), f"{chemin}.max", err)
        if _nombre(axe.get("min")) and _nombre(axe.get("max")) and not axe["min"] < axe["max"]:
            err(f"{chemin} : min doit être inférieur à max")


FORMATS_LIBELLE_X = {"date": ("day", "monthYear", "full", "year"), "category": ("full", "short")}
UNITES_X = ("days", "months", "years")


def _date_iso(v) -> bool:
    if not (isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v)):
        return False
    try:
        date.fromisoformat(v)
        return True
    except ValueError:
        return False


def _controler_axe_y(axe, err) -> None:
    """P10-12 : style.axisY — min / max (nombre ou null, min < max) et ticks facultatifs { majorStep, minorStep, minorMode } (même schéma que
    l'axe X numérique). Parité : contrats.js › validateAxisY."""
    if not isinstance(axe, dict):
        return
    _min_max(axe, "style.axisY", err)
    _LIGNE_AXE(axe.get("line"), "style.axisY.line", err)   # P11-29
    _controler_style_texte(axe.get("labelStyle"), "style.axisY.labelStyle", err)   # P10-15 : apparence des libellés (facultatif)
    _controler_style_texte(axe.get("titleStyle"), "style.axisY.titleStyle", err)   # P10-17 : style du titre de l'axe (facultatif)
    graduations = axe.get("ticks")
    if graduations is None:
        return
    if not isinstance(graduations, dict) or set(graduations) - {"majorStep", "minorStep", "minorMode"}:
        err("style.axisY.ticks : objet { majorStep, minorStep, minorMode } attendu")
        return
    for pas in ("majorStep", "minorStep"):
        v = graduations.get(pas)
        if v is not None and not (_nombre(v) and not isinstance(v, bool) and v > 0):
            err(f"style.axisY.ticks.{pas} : nombre strictement positif ou null attendu")
    mode = graduations.get("minorMode")
    if mode not in (None, "none", "auto", "custom"):
        err("style.axisY.ticks.minorMode : none, auto, custom ou null attendu")
    pas_mineur = graduations.get("minorStep")
    if mode == "custom" and not (_nombre(pas_mineur) and not isinstance(pas_mineur, bool) and pas_mineur > 0):
        err("style.axisY.ticks.minorMode : custom exige ticks.minorStep (nombre strictement positif)")


_CLES_GRILLE = {"value": {"minor", "color", "widthPt", "dash", "intensity"}, "category": {"show", "every", "minor", "color", "widthPt", "dash", "intensity"}}


def _controler_quadrillage(grille, err) -> None:
    """P10-13 : style.gridlines { value, category } facultatif — réglages visuels du quadrillage par axe (affichage de l'axe des valeurs :
    style.showGridlines). Ignoré par les camemberts et anneaux. Parité : contrats.js › validateGridlines."""
    if grille is None:
        return
    if not isinstance(grille, dict):
        err("style.gridlines : objet attendu")
        return
    for cle in set(grille) - {"value", "category"}:
        err(f"style.gridlines : clé inconnue « {cle} »")
    for role in ("value", "category"):
        c, chemin = grille.get(role), f"style.gridlines.{role}"
        if c is None:
            continue
        if not isinstance(c, dict):
            err(f"{chemin} : objet attendu")
            continue
        for cle in set(c) - _CLES_GRILLE[role]:
            err(f"{chemin} : clé inconnue « {cle} »")
        for cle in ("show", "minor"):
            if c.get(cle) is not None and not isinstance(c[cle], bool):
                err(f"{chemin}.{cle} : booléen attendu")
        n = c.get("every")
        if n is not None and not (isinstance(n, int) and not isinstance(n, bool) and 1 <= n <= 1000):
            err(f"{chemin}.every : entier de 1 à 1000 attendu")
        couleur = c.get("color")
        if couleur is not None and not (isinstance(couleur, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", couleur)):
            err(f"{chemin}.color : #RRGGBB ou null attendue")
        largeur = c.get("widthPt")
        if largeur is not None and not (_nombre(largeur) and not isinstance(largeur, bool) and 0.25 <= largeur <= 6):
            err(f"{chemin}.widthPt : de 0,25 à 6 pt attendu")
        if c.get("dash") not in (None, "solid", "dash", "dot"):
            err(f"{chemin}.dash : solid, dash, dot ou null attendu")
        if c.get("intensity") not in (None, "full", "medium", "light"):
            err(f"{chemin}.intensity : full, medium, light ou null attendu")


def _controler_disposition_x(lay, x_kind, err) -> None:
    """P12-30 : style.axisX.labelLayout (facultatif, axe de dates) = { density, angle, fontSizePt, minFontPt }."""
    if lay is None:
        return
    if not isinstance(lay, dict) or x_kind != "date" or set(lay) - {"density", "angle", "fontSizePt", "minFontPt"}:
        err("style.axisX.labelLayout : objet { density, angle, fontSizePt, minFontPt } réservé aux axes de dates")
        return
    if lay.get("density") not in (None, "auto", "sparse", "dense"):
        err("style.axisX.labelLayout.density : auto, sparse, dense ou null attendu")
    angle = lay.get("angle")
    if isinstance(angle, bool) or angle not in (None, "auto", 0, 30, 45, 60):
        err("style.axisX.labelLayout.angle : auto, 0, 30, 45, 60 ou null attendu")
    for cle, bas, haut in (("fontSizePt", 6, 24), ("minFontPt", 6, 12)):
        v = lay.get(cle)
        if v is not None and not (_nombre(v) and not isinstance(v, bool) and bas <= v <= haut):
            err(f"style.axisX.labelLayout.{cle} : de {bas} à {haut} pt ou null attendu")


def _controler_axe_x(axe, x_kind, err) -> None:
    """P10-11 : style.axisX facultatif. min / max : date ISO si xKind = date, nombre sinon ; labelFormat (dates et catégories) ;
    ticks {mode, keepLast, majorStep, majorUnit, minorStep, minorUnit}. Parité : contrats.js › validateAxisX."""
    if not isinstance(axe, dict):
        return
    for cle in ("min", "max"):
        v = axe.get(cle)
        if x_kind == "date":
            if v is not None and not _date_iso(v):
                err(f"style.axisX.{cle} : date ISO AAAA-MM-JJ ou null attendu (xKind date)")
        else:
            _nombre_ou_nul(v, f"style.axisX.{cle}", err)
    _LIGNE_AXE(axe.get("line"), "style.axisX.line", err)   # P11-29
    _controler_style_texte(axe.get("labelStyle"), "style.axisX.labelStyle", err)   # P10-15 : apparence des libellés (facultatif)
    _controler_style_texte(axe.get("titleStyle"), "style.axisX.titleStyle", err)   # P10-17 : style du titre de l'axe (facultatif)
    _controler_disposition_x(axe.get("labelLayout"), x_kind, err)   # P12-30
    mini, maxi = axe.get("min"), axe.get("max")
    if x_kind == "date" and _date_iso(mini) and _date_iso(maxi) and not mini < maxi:
        err("style.axisX : min doit être inférieur à max")
    if x_kind != "date" and _nombre(mini) and _nombre(maxi) and not mini < maxi:
        err("style.axisX : min doit être inférieur à max")
    fmt = axe.get("labelFormat")
    if fmt is not None and fmt not in FORMATS_LIBELLE_X.get(x_kind, ()):
        err(f"style.axisX.labelFormat : {'/'.join(FORMATS_LIBELLE_X.get(x_kind, ())) or 'non applicable'} ou null attendu")
    if axe.get("timeScale") not in (None, "time", "index"):
        err("style.axisX.timeScale : time, index ou null attendu")   # absent = espacement historique par observation
    graduations = axe.get("ticks")
    if graduations is None:
        return
    if not isinstance(graduations, dict) or set(graduations) - {"mode", "keepLast", "majorStep", "majorUnit", "minorStep", "minorUnit", "minorMode"}:
        err("style.axisX.ticks : objet { mode, keepLast, majorStep, majorUnit, minorStep, minorUnit, minorMode } attendu")
        return
    if graduations.get("mode") not in (None, "classic", "smart"):
        err("style.axisX.ticks.mode : classic, smart ou null attendu")
    _BOOL(graduations.get("keepLast"), "style.axisX.ticks.keepLast", err)
    mode_mineur = graduations.get("minorMode")
    if mode_mineur not in (None, "none", "auto", "custom"):
        err("style.axisX.ticks.minorMode : none, auto, custom ou null attendu")
    pas_mineur = graduations.get("minorStep")
    if mode_mineur == "custom" and not (_nombre(pas_mineur) and not isinstance(pas_mineur, bool) and pas_mineur > 0):
        err("style.axisX.ticks.minorMode : custom exige ticks.minorStep (nombre strictement positif)")
    for pas in ("majorStep", "minorStep"):
        v = graduations.get(pas)
        if v is not None and not (_nombre(v) and not isinstance(v, bool) and v > 0):
            err(f"style.axisX.ticks.{pas} : nombre strictement positif ou null attendu")
    for unite in ("majorUnit", "minorUnit"):
        v = graduations.get(unite)
        if v is not None and (v not in UNITES_X or x_kind != "date"):
            err(f"style.axisX.ticks.{unite} : days, months ou years (axe de dates) ou null attendu")


def _pourcentage_interdit(etiquettes, genre, chemin, err) -> None:
    if isinstance(etiquettes, dict) and etiquettes.get("content") in ("percent", "categoryPercent") and genre not in CAMEMBERTS:
        err(f"{chemin}.content : percent et categoryPercent réservés aux camemberts et anneaux")


def _controler_parts(contenu: dict, style: dict, genre: str, err) -> None:
    parts = contenu.get("slices")
    if not isinstance(parts, list) or not parts:
        err(f"content.slices : parts attendues (1 à {MAX_PARTS})")
        parts = parts if isinstance(parts, list) else []
    elif len(parts) > MAX_PARTS:
        err(f"content.slices : de 1 à {MAX_PARTS} parts ({len(parts)})")
    cles = []
    for i, p in enumerate(parts):
        _PART(p, f"content.slices[{i}]", err)
        if not isinstance(p, dict):
            err(f"content.slices[{i}] : part non objet")
        elif isinstance(p.get("sliceKey"), str):
            if p["sliceKey"] in cles:
                err(f"content.slices[{i}].sliceKey : sliceKey dupliqué « {p['sliceKey']} »")
            cles.append(p["sliceKey"])
    styles = style.get("sliceStyles")
    if not isinstance(styles, dict):
        err("style.sliceStyles obligatoire (une entrée par part)")
        styles = {}
    for cle in cles:
        if cle not in styles:
            err(f"style.sliceStyles manquant pour {cle}")
    for cle, valeur in styles.items():
        if cle not in cles:
            err(f"style.sliceStyles orphelin {cle}")
        _STYLE_PART(valeur, f"style.sliceStyles.{cle}", err)
    camembert = style.get("pie")
    _objet({"startAngleDeg": _entier_borne(0, 359), "holeRatio": _aucune,
            "sort": _parmi(("none", "desc", "asc"), "none, desc ou asc attendu"),
            "arc": _parmi(ARCS, "full ou half attendu")})(camembert, "style.pie", err)
    trou = camembert.get("holeRatio") if isinstance(camembert, dict) else None
    if genre == "pie" and trou is not None and trou != 0:
        err("style.pie.holeRatio : 0 pour un camembert")
    if genre == "doughnut" and trou is not None and not _nombre(trou, 0.1, 0.9):
        err("style.pie.holeRatio : de 0,1 à 0,9 pour un anneau")
    # P6-15 (proposition) : demi-anneau = anneau dessiné sur le demi-cercle supérieur, orientation fixe
    if isinstance(camembert, dict) and camembert.get("arc") == "half":
        if genre != "doughnut":
            err("style.pie.arc : « half » réservé à l'anneau (demi-anneau)")
        if camembert.get("startAngleDeg") not in (None, 0):
            err("style.pie.startAngleDeg : 0 pour un demi-anneau (orientation fixe)")


# P10-03 / P10-05 (extension additive validée le 17/11) : composants internes
# d'un graphique. Mêmes règles que contrats.js (validateChartZones). Fractions de la Chart Area (c:manualLayout, edge).
DISPOSITION_CADRES = ("plot", "legend", "description")
DISPOSITION_POINTS = ("title", "axisTitleX", "axisTitleY")
CLES_ZONE_TRACAGE = ("background", "opacity", "frameBorder")


def _fraction(v) -> bool:
    return _nombre(v, 0, 1)


def _controler_zones(style: dict, err) -> None:
    # D9-C (arbitrage du 17/11) : demi-anneau = layout et plotArea permis, en sommeil (ignorés au rendu et à l'export)
    opacite = style.get("backgroundOpacity")
    if opacite is not None and not _fraction(opacite):
        err("style.backgroundOpacity : de 0 à 1 attendue")
    disposition, zone = style.get("layout"), style.get("plotArea")
    if disposition is not None:
        if not isinstance(disposition, dict):
            err("style.layout : objet attendu")
        else:
            for cle, b in disposition.items():
                ou = f"style.layout.{cle}"
                if cle not in DISPOSITION_CADRES + DISPOSITION_POINTS:
                    err(f"style.layout : clé inconnue « {cle} »")
                    continue
                cadre = cle in DISPOSITION_CADRES
                attendues = {"x", "y", "w", "h"} if cadre else {"x", "y"}
                if not isinstance(b, dict) or set(b) != attendues:
                    err(f"{ou} : clés attendues {', '.join(sorted(attendues))}")
                    continue
                if not (_fraction(b["x"]) and _fraction(b["y"])):
                    err(f"{ou} : x et y de 0 à 1 attendus")
                    continue
                if cadre:
                    if not (_nombre(b["w"], 0, 1) and b["w"] > 0 and _nombre(b["h"], 0, 1) and b["h"] > 0):
                        err(f"{ou} : w et h de plus de 0 à 1 attendus")
                    elif b["x"] + b["w"] > 1 + 1e-6 or b["y"] + b["h"] > 1 + 1e-6:
                        err(f"{ou} : le cadre sort de la zone du graphique")
    if zone is not None:
        if not isinstance(zone, dict):
            err("style.plotArea : objet attendu")
            return
        for cle in zone:
            if cle not in CLES_ZONE_TRACAGE:
                err(f"style.plotArea : clé inconnue « {cle} »")
        fond = zone.get("background")
        if fond is not None and not couleur_valide(fond):
            err("style.plotArea.background : #RRGGBB ou null attendue")
        if zone.get("opacity") is not None and not _fraction(zone["opacity"]):
            err("style.plotArea.opacity : de 0 à 1 attendue")
        cadre = zone.get("frameBorder")
        if cadre is not None:
            _CADRE(cadre, "style.plotArea.frameBorder", err)
            cotes = cadre.get("sides") if isinstance(cadre, dict) and isinstance(cadre.get("sides"), dict) else {}
            if not all(cotes.get(c) is True for c in COTES_CADRE):
                err("style.plotArea.frameBorder : contour natif sur les quatre côtés (sides tous à true)")


# P10-06 (arbitrages du 18/11) : texte de composant (style unique pour tout le texte), additif et facultatif.
# Mêmes règles que contrats.js (validateChartTexts) ; aucune bordure.
CLES_STYLE_TEXTE = ("fontFamily", "fontSizePt", "bold", "italic", "underline", "color", "highlightColor", "align")
POSITIONS_TEXTE = ("top", "bottom", "left", "right")
CLES_DESCRIPTION = ("show", "text", "position", "style")
DESCRIPTION_MAX = 500


def _controler_style_texte(ts, chemin, err) -> None:
    if ts is None:
        return
    if not isinstance(ts, dict):
        err(f"{chemin} : objet attendu")
        return
    for cle, v in ts.items():
        if cle not in CLES_STYLE_TEXTE:
            err(f"{chemin} : clé inconnue « {cle} »")
        elif v is None:
            continue
        elif cle == "fontFamily" and not _police(v):
            err(f"{chemin}.{cle} : police invalide")
        elif cle == "fontSizePt" and not _nombre(v, 1, 4000):
            err(f"{chemin}.{cle} : taille hors bornes (1 à 4 000 pt)")
        elif cle in ("bold", "italic", "underline") and not isinstance(v, bool):
            err(f"{chemin}.{cle} : booléen attendu")
        elif cle in ("color", "highlightColor") and not couleur_valide(v):
            err(f"{chemin}.{cle} : couleur #RRGGBB ou null attendue")
        elif cle == "align" and v not in ("left", "center", "right"):
            err(f"{chemin}.{cle} : left, center ou right attendu")


def _controler_textes(style: dict, err) -> None:
    _controler_style_texte(style.get("titleStyle"), "style.titleStyle", err)
    _controler_style_texte(style.get("legendStyle"), "style.legendStyle", err)   # P10-07 : style de texte de la légende (facultatif)
    m = style.get("chartMargins")   # P10-10 : marges intérieures (facultatif ; absent = automatique), mêmes règles que contrats.js
    if m is not None:
        if not isinstance(m, dict):
            err("style.chartMargins : objet attendu")
        else:
            for cle in m:
                if cle not in ("mode", "top", "right", "bottom", "left"):
                    err(f"style.chartMargins : clé inconnue « {cle} »")
            if m.get("mode") not in ("compact", "large", "custom"):
                err("style.chartMargins.mode : compact, large ou custom attendu")
            for cle in ("top", "right", "bottom", "left"):
                if not _nombre(m.get(cle), 0, 60):
                    err(f"style.chartMargins.{cle} : nombre de 0 à 60 pt requis")
    if style.get("titlePosition") is not None and style["titlePosition"] not in POSITIONS_TEXTE:
        err("style.titlePosition : top, bottom, left ou right attendu")
    d = style.get("description")
    if d is None:
        return
    if not isinstance(d, dict):
        err("style.description : objet attendu")
        return
    for cle, v in d.items():
        if cle not in CLES_DESCRIPTION:
            err(f"style.description : clé inconnue « {cle} »")
        elif v is None:
            continue
        elif cle == "show" and not isinstance(v, bool):
            err("style.description.show : booléen attendu")
        elif cle == "text" and not (isinstance(v, str) and len(v) <= DESCRIPTION_MAX):
            err("style.description.text : texte de 500 caractères au plus attendu")
        elif cle == "position" and v not in POSITIONS_TEXTE:
            err("style.description.position : top, bottom, left ou right attendu")
    _controler_style_texte(d.get("style"), "style.description.style", err)


def _controler_remplissages(zones, err) -> None:
    if not isinstance(zones, list):
        err("style.fillZones : liste attendue")
        return
    vues = set()

    def cle(v):
        return isinstance(v, str) and CLE_LOCALE.fullmatch(v)

    for i, z in enumerate(zones):
        w = f"style.fillZones[{i}]"
        if not isinstance(z, dict):
            err(f"{w} : objet attendu")
            continue
        for k in z.keys() - {"id", "mode", "seriesA", "seriesB", "color", "opacity", "enabled"}:
            err(f"{w} : clé inconnue « {k} »")
        identifiant, a, b = z.get("id"), z.get("seriesA"), z.get("seriesB")
        if not cle(identifiant) or identifiant in vues:
            err(f"{w}.id : clé unique attendue")
        else:
            vues.add(identifiant)
        if not cle(a):
            err(f"{w}.seriesA : clé de série attendue")
        if z.get("mode") == "between":
            if not cle(b) or b == a:
                err(f"{w}.seriesB : autre clé de série attendue")
        elif z.get("mode") != "under" or "seriesB" in z:
            err(f"{w} : mode under sans série B ou between attendu")
        if not isinstance(z.get("color"), str) or not couleur_valide(z["color"]):
            err(f"{w}.color : couleur #RRGGBB attendue")
        if not _entier(z.get("opacity"), 0, 100):
            err(f"{w}.opacity : entier de 0 à 100 attendu")
        if not isinstance(z.get("enabled"), bool):
            err(f"{w}.enabled : booléen attendu")


def _controler_graphe(contenu: dict, style: dict, err) -> None:
    _CADRE(style.get("frameBorder"), "style.frameBorder", err)   # P9-03
    _controler_zones(style, err)
    if "fillZones" in style:
        _controler_remplissages(style["fillZones"], err)
    _controler_textes(style, err)   # P10-06
    ecart = style.get("gapWidthPct")   # P10-15 : espacement des colonnes (gapWidth OOXML : % de la largeur d'une colonne), facultatif
    if ecart is not None and (isinstance(ecart, bool) or not _nombre(ecart, 0, 500)):
        err("style.gapWidthPct : de 0 à 500 attendu")
    # Base 100 (style.rebase) : booléen facultatif, affichage seul ; sans effet hors courbes / aires non empilées (le type et
    # l'empilement restent modifiables sans le retirer). Parité : contrats.js.
    _BOOL(style.get("rebase"), "style.rebase", err)
    genre, axe_x = contenu.get("chartType"), contenu.get("xKind")
    if genre not in TYPES_GRAPHE:
        err(f"content.chartType inconnu : {genre!r}")
        return
    if axe_x not in GENRES_X:
        err(f"content.xKind inconnu : {axe_x!r}")
    if (genre == "scatter") != (axe_x == "number"):
        err("content.xKind : scatter et xKind « number » vont ensemble")
    if "benchmark" in contenu:   # P11-36 : benchmark synthétique (configuration enregistrée, contrôle strict)
        from . import benchmark
        benchmark.controler(contenu["benchmark"], err)
    series = contenu.get("series") if isinstance(contenu.get("series"), list) else []
    styles_series = style.get("seriesStyles") if isinstance(style.get("seriesStyles"), dict) else {}
    if genre in CAMEMBERTS:
        if axe_x != "category":
            err("content.xKind : « category » attendu pour un camembert ou un anneau")
        if series or styles_series:
            err("content.series : un camembert ou un anneau n'a ni series ni seriesStyles")
        _controler_parts(contenu, style, genre, err)
    else:
        if "slices" in contenu:
            err("content.slices réservé aux camemberts et anneaux")
        if "sliceStyles" in style or "pie" in style:
            err("style.sliceStyles et style.pie réservés aux camemberts et anneaux")
    for i, s in enumerate(series):
        if not isinstance(s, dict):
            continue
        if "percentNature" in s and s["percentNature"] not in ("cumulative", "other"):   # P12-35 (C1)
            err(f"content.series[{i}].percentNature : cumulative ou other attendu")
        if "synthetic" in s:
            from .synthetic_benchmarks import controler_serie
            controler_serie(s, contenu, style, err)
        if "xSource" in s:
            if genre != "scatter":
                err(f"content.series[{i}].xSource : xSource réservé au nuage de points")
            _SOURCE_X(s["xSource"], f"content.series[{i}].xSource", err)
        if genre == "scatter":
            for j, pt in enumerate(s.get("cachedPoints") or []):
                chemin = f"content.series[{i}].cachedPoints[{j}]"
                if not isinstance(pt, dict) or not _nombre(pt.get("x")) or not _nombre(pt.get("y")):
                    err(f"{chemin} : x et y numériques attendus")
                elif pt.get("date") is not None and not _date(pt["date"]):
                    err(f"{chemin}.date : date AAAA-MM-JJ attendue")
    secondaires = 0
    for cle, st in styles_series.items():
        chemin = f"style.seriesStyles.{cle}"
        if not isinstance(st, dict):
            err(f"{chemin} : objet attendu")
            continue
        type_serie = st.get("chartType")
        if type_serie is not None:
            if type_serie not in COMBINABLES:
                err(f"{chemin}.chartType : column, line, area ou null attendu")
            elif genre not in COMBINABLES:
                err(f"{chemin}.chartType : type par série seulement si le type principal est column, line ou area")
        axe = st.get("axis")
        if axe not in (None, "primary", "secondary"):
            err(f"{chemin}.axis : axis primary ou secondary attendu")
        secondaires += axe == "secondary"
        _borne(1, 20, " pt")(st.get("markerSizePt"), f"{chemin}.markerSizePt", err)
        _BOOL(st.get("showLine"), f"{chemin}.showLine", err)
        _borne(0, 1)(st.get("lineOpacity"), f"{chemin}.lineOpacity", err)   # P12-07 : opacité de la courbe (absente = 100 %)
        _ETIQUETTES_SERIE(st.get("dataLabels"), f"{chemin}.dataLabels", err)
        _pourcentage_interdit(st.get("dataLabels"), genre, f"{chemin}.dataLabels", err)
    if secondaires:
        if genre not in COMBINABLES:
            err("axe secondaire : type principal line, column ou area attendu")
        if not isinstance(style.get("axisY2"), dict):
            err("style.axisY2 obligatoire pour une série secondaire")
        if secondaires == len(styles_series):
            err("au moins une série doit rester sur l'axe principal")
    _AXE_Y2(style.get("axisY2"), "style.axisY2", err)
    _min_max(style.get("axisY2"), "style.axisY2", err)
    _controler_axe_y(style.get("axisY"), err)   # P10-12
    _controler_quadrillage(style.get("gridlines"), err)   # P10-13
    _controler_axe_x(style.get("axisX"), axe_x, err)   # P10-11 : bornes ISO (dates), labelFormat, ticks — facultatifs
    _ETIQUETTES(style.get("dataLabels"), "style.dataLabels", err)
    _pourcentage_interdit(style.get("dataLabels"), genre, "style.dataLabels", err)
    empilement = style.get("stacking")   # v1.5 proposée (T05.26) : un seul type, axe principal seul
    if empilement is not None:
        if not isinstance(empilement, str) or empilement not in EMPILEMENTS:
            err("style.stacking : stacked, percent ou null attendu")
        elif genre not in EMPILABLES:
            err("style.stacking : réservé à column, bar et area")
        elif any(isinstance(st, dict) and (st.get("chartType") not in (None, genre) or st.get("axis") == "secondary")
                 for st in styles_series.values()):
            err("style.stacking : ni type par série ni axe secondaire")


# -- liaisons (G4) ---------------------------------------------------------------------------------

def _references(contenu: dict):
    """(bindingId, rôle attendu, chemin) de chaque référence connue du § 8."""
    for i, p in enumerate(contenu.get('paragraphs') if isinstance(contenu.get('paragraphs'), list) else []):
        for j, r in enumerate(p.get('runs') if isinstance(p, dict) and isinstance(p.get('runs'), list) else []):
            if isinstance(r, dict) and isinstance(r.get('field'), dict):
                yield r['field'].get('bindingId'), 'cell', f'content.paragraphs[{i}].runs[{j}].field'
    for i, s in enumerate(contenu.get("series") if isinstance(contenu.get("series"), list) else []):
        if isinstance(s, dict):
            yield s.get("bindingId"), "series", f"content.series[{i}]"
            if isinstance(s.get("xSource"), dict):
                yield s["xSource"].get("bindingId"), "series", f"content.series[{i}].xSource (série X)"
    for i, r in enumerate(contenu.get("rows") if isinstance(contenu.get("rows"), list) else []):
        if isinstance(r, dict) and isinstance(r.get("cells"), dict):
            for c, cellule in r["cells"].items():
                if isinstance(cellule, dict):
                    yield cellule.get("bindingId"), "cell", f"content.rows[{i}].cells.{c}"
                    if isinstance(cellule.get("formula"),dict):
                        yield cellule["formula"].get("sourceBindingId"), "series", f"content.rows[{i}].cells.{c}.formula"
    for i, p in enumerate(contenu.get("slices") if isinstance(contenu.get("slices"), list) else []):
        if isinstance(p, dict):
            yield p.get("bindingId"), "cell", f"content.slices[{i}]"


def _controler_roles(el: dict, err) -> None:
    roles = {b.get("bindingId"): b.get("role") for b in el.get("bindings") or []
             if isinstance(b, dict) and isinstance(b.get("bindingId"), str)}
    for ref, role, chemin in _references(el["content"]):
        if isinstance(ref, str) and ref in roles and roles[ref] != role:
            err(f"{chemin} : liaison {ref} : rôle « {role} » attendu (rôle actuel : {roles[ref]!r})")


# -- images (T05.24) -------------------------------------------------------------------------------

# Rognage non destructif `style.crop` : fractions de la largeur (left, right) et de la hauteur (top, bottom) de l'image
# source, mesurées depuis chaque bord vers l'intérieur (a:srcRect de PowerPoint / 100 000). Absent ou null : image entière.
COTES_ROGNAGE = ("left", "top", "right", "bottom")
SOMME_ROGNAGE_MAX = 0.99   # 1 % de l'image au moins reste visible dans chaque dimension


def _controler_rognage(rognage, err) -> None:
    if rognage is None:
        return
    if not isinstance(rognage, dict):
        err("style.crop : objet attendu")
        return
    for cle in rognage:
        if cle not in COTES_ROGNAGE:
            err(f"style.crop : clé inconnue « {cle} »")
    if not all(_nombre(rognage.get(cote), 0, 1) for cote in COTES_ROGNAGE):
        for cote in COTES_ROGNAGE:
            if not _nombre(rognage.get(cote), 0, 1):
                err(f"style.crop.{cote} : nombre de 0 à 1 attendu")
        return
    if rognage["left"] + rognage["right"] > SOMME_ROGNAGE_MAX:
        err("style.crop : left + right de 0,99 au plus (1 % de l'image conservé)")
    if rognage["top"] + rognage["bottom"] > SOMME_ROGNAGE_MAX:
        err("style.crop : top + bottom de 0,99 au plus (1 % de l'image conservé)")


_ID_THEME_APPLIQUE = re.compile(r"[a-z0-9-]{1,64}")
_MAX_THEME_APPLIQUE = 50000
# Contre-audit V108 : LISTE BLANCHE des chemins de style qu'un thème peut écrire (et donc restaurer), par genre ; "*" = clé locale
# (rowKey, columnKey, seriesKey, sliceKey). Tout autre chemin est refusé (données, bornes / formats / titres d'axes, dates, séries,
# contenu, segments __proto__ / prototype / constructor). Parité exacte : contrats.js › APPLIED_THEME_PATHS.
_TEXTE_THEME = ("fontFamily", "fontSizePt", "bold", "italic", "underline", "color", "highlightColor", "align")
_CHEMINS_THEME_APPLIQUE = {
    "table": [(("cellStyles",), "*", "*", ("background", "color", "bold", "fontSizePt", "align", "borders", "fontFamily"))],
    "chart": [
        (("background", "backgroundOpacity", "frameBorder", "fontFamily", "fontSizePt", "gapWidthPct", "showGridlines"),),
        (("titleStyle", "legendStyle"), _TEXTE_THEME),
        (("axisX", "axisY"), ("labelStyle",), _TEXTE_THEME),
        (("plotArea",), ("background", "opacity", "frameBorder")),
        (("gridlines",), ("value",), ("color", "widthPt", "dash", "intensity")),
        (("gridlines",), ("category",), ("show", "color", "widthPt", "dash", "intensity")),
        (("dataLabels",), ("show", "position", "content", "fontSizePt", "color", "lastPointOnly", "hideAll")),
        (("description",), ("show", "position")),
        (("description",), ("style",), _TEXTE_THEME),
        (("seriesStyles",), "*", ("color", "lineWidthPt", "showMarkers", "markerSizePt")),
        (("sliceStyles",), "*", ("color",)),
    ],
}
_SEGMENTS_INTERDITS = ("__proto__", "prototype", "constructor")


def chemin_theme_autorise(genre, p) -> bool:
    """Chemin `p` d'une écriture de thème autorisé pour ce genre (parité contrats.js › appliedThemePathOk)."""
    motifs = _CHEMINS_THEME_APPLIQUE.get(genre) if genre in ("table", "chart") else None
    if not motifs or not isinstance(p, list):
        return False
    return any(len(m) == len(p) and all(isinstance(k, str) and k not in _SEGMENTS_INTERDITS
                                        and (CLE_LOCALE.fullmatch(k) if seg == "*" else k in seg) for seg, k in zip(m, p))
               for m in motifs)


def _controler_theme_applique(trace, genre: str, err) -> None:
    """P10-21 : trace FACULTATIVE du thème appliqué (theme-apply.js) — style.appliedTheme = { kind, id, owned: [{ p, h, o?, v }] } ; parité contrats.js."""
    if trace is None:
        return
    w = "style.appliedTheme"
    if not isinstance(trace, dict) or set(trace) != {"kind", "id", "owned"}:
        err(f"{w} : {{ kind, id, owned }} attendu")
        return
    if trace["kind"] != genre:
        err(f"{w}.kind : « {genre} » attendu")
    if not isinstance(trace["id"], str) or not _ID_THEME_APPLIQUE.fullmatch(trace["id"]):
        err(f"{w}.id : identifiant de thème attendu")
    owned = trace["owned"]
    if not isinstance(owned, list) or len(owned) > _MAX_THEME_APPLIQUE:
        err(f"{w}.owned : liste de {_MAX_THEME_APPLIQUE} écritures au plus attendue")
        return
    for i, x in enumerate(owned):
        ok = (isinstance(x, dict) and isinstance(x.get("p"), list) and type(x.get("h")) is bool
              and set(x) == ({"p", "h", "o", "v"} if x["h"] else {"p", "h", "v"}))
        if not ok:
            err(f"{w}.owned[{i}] : {{ p, h, o?, v }} attendu")
            return
        if not chemin_theme_autorise(genre, x["p"]):
            err(f"{w}.owned[{i}].p : chemin de style non autorisé pour un thème")
            return


# -- point d'entrée ---------------------------------------------------------------------------------

def erreurs_element(el: dict, err) -> None:
    """Règles G3 à G8 d'un élément dont `content` (et `style`, s'il existe) sont des objets."""
    for conteneur, cle, chemin in couleurs_non_conformes(el):
        err(f"{chemin} : couleur #RRGGBB ou null attendue (reçu {conteneur[cle]!r:.40})")
    contenu, style = el["content"], el.get("style") or {}
    _restore_stroke(el, err)   # P9 clôture (D6) : tous les types (refus hors des formes pleines)
    _controler_roles(el, err)
    genre = el.get("kind")
    if genre == "text":
        _STYLE_ZONE_TEXTE(el.get("style"), "style", err)
        _controler_texte(contenu, err)
    elif genre == "table":
        _controler_tableau(contenu, style, err)
        _controler_theme_applique(style.get("appliedTheme"), "table", err)   # P10-21
    elif genre == "chart":
        _controler_graphe(contenu, style, err)
        _controler_theme_applique(style.get("appliedTheme"), "chart", err)   # P10-21
    elif genre == "shape":
        _controler_forme(el, err)
    elif genre == "image":
        if not src_valide(contenu.get("src")):
            err(f"content.src : adresse d'image non conforme ({str(contenu.get('src'))[:60]!r})")
        _controler_rognage(style.get("crop") if isinstance(style, dict) else None, err)
