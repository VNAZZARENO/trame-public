"""Catalogue partagé de palettes et thèmes : pas de donnée financière, écriture atomique et révision."""
from __future__ import annotations

import copy
import re
import unicodedata

from config import Settings
from . import fichiers, poc2, projets
from .poc2 import CONTENUS_ETIQUETTE, POSITIONS_ETIQUETTE, POSITIONS_TEXTE, _police

_HEX = re.compile(r"#[0-9A-Fa-f]{6}")
_ID = re.compile(r"[a-z0-9-]{1,64}")
# P10-14 : styles individuels d'un thème de tableau (facultatif) = grille d'aperçu 5 lignes x 6 colonnes, une entrée par cellule (dict, éventuellement vide),
# mêmes règles que style.cellStyles (poc2._STYLE_CELLULE) restreintes à l'apparence ; couleurs #RRGGBB ou null
CELLULES_THEME = 30
_CLES_CELLULE_THEME = {"background", "color", "bold", "fontSizePt", "align", "borders", "fontFamily"}


def _cellules(cells):
    if not isinstance(cells, list) or len(cells) != CELLULES_THEME:
        _invalid(f"thème : {CELLULES_THEME} styles de cellule attendus (cells).")
    erreurs = []
    for i, c in enumerate(cells):
        if not isinstance(c, dict):
            _invalid(f"thème : cells[{i}] objet attendu.")
        for cle in c:
            if cle not in _CLES_CELLULE_THEME:
                _invalid(f"thème : cells[{i}] clé inconnue « {cle} ».")
        poc2._STYLE_CELLULE(c, f"cells[{i}]", erreurs.append)
        cotes = c.get("borders") if isinstance(c.get("borders"), dict) else {}
        couleurs = [c.get("background"), c.get("color")] + [cotes[s].get("color") for s in ("top", "right", "bottom", "left") if isinstance(cotes.get(s), dict)]
        if any(v is not None and (not isinstance(v, str) or not _HEX.fullmatch(v)) for v in couleurs):
            _invalid(f"thème : cells[{i}] couleur #RRGGBB attendue.")
    if erreurs:
        _invalid("thème : " + erreurs[0])


_BASE = ["#FFFFFF", "#101828", "#F2F4F7", "#344054", "#1D4274", "#24528F", "#028282", "#CC9017", "#96174B", "#1BAF7A"]
_DEFAULT = {"revision": 0, "activePalette": "actuelle", "palettes": [
    {"id": "actuelle", "name": "Actuelle", "colors": _BASE},
    {"id": "contraste", "name": "Contraste", "colors": ["#FFFFFF", "#101828", "#1D4274", "#96174B", "#028282", "#344054", "#CC9017", "#1BAF7A", "#24528F", "#F2F4F7"]},
    {"id": "standard", "name": "Standard", "colors": ["#C00000", "#FF0000", "#FFC000", "#FFFF00", "#92D050", "#00B050", "#00B0F0", "#0070C0", "#002060", "#7030A0"]}], "themes": []}


def _invalid(message):
    raise projets.ProjetInvalide("Catalogue de thèmes : " + message)


_CLES_STYLE_GRAPHIQUE = {"gridlines", "axisX", "axisY", "gapWidthPct", "palette", "lineWidthPt", "markerSizePt", "showMarkers", "background", "backgroundOpacity", "frameBorder", "plotArea", "titleStyle",
                         "legendStyle", "showGridlines", "fontFamily", "fontSizePt", "description", "dataLabels"}
_CLES_TEXTE = {"fontFamily", "fontSizePt", "bold", "italic", "underline", "color", "highlightColor", "align"}


def _blanc(s):
    """Convention commune JS / Python (P10 intégration, D6) : une chaîne est « vide » si elle ne contient que des espaces, séparateurs ou caractères de contrôle / de
    format invisibles (catégories Unicode Cc, Cf, Z*, espaces) ; aucune normalisation destructive du nom enregistré."""
    return all(unicodedata.category(c) in ("Cc", "Cf", "Zs", "Zl", "Zp") or c.isspace() for c in s)


def _nom_valide(n):
    """Nom : chaîne non vide au sens de `_blanc`, 80 POINTS DE CODE au plus (comme Array.from côté JS), sans caractère de contrôle ASCII."""
    return isinstance(n, str) and not _blanc(n) and len(n) <= 80 and not any(ord(c) < 32 for c in n)


def _nombre(v, a, b):
    return type(v) in (int, float) and v == v and v not in (float("inf"), float("-inf")) and a <= v <= b


def _couleur(v):
    return isinstance(v, str) and _HEX.fullmatch(v) is not None


def _bool(v):
    return type(v) is bool


def _cles(o, autorisees):
    return isinstance(o, dict) and set(o) <= set(autorisees)


def _bordure(b):
    """Contour d'apparence : aucune valeur nulle (propriété absente = non définie), côtés connus seulement."""
    return (_cles(b, ("enabled", "sides", "widthPt", "dash", "color")) and ("enabled" not in b or _bool(b["enabled"]))
            and ("widthPt" not in b or _nombre(b["widthPt"], 0.25, 12)) and ("dash" not in b or b["dash"] in ("solid", "dashed", "dotted"))
            and ("color" not in b or _couleur(b["color"]))
            and ("sides" not in b or (_cles(b["sides"], ("top", "right", "bottom", "left")) and all(_bool(v) for v in b["sides"].values()))))


def _texte(t):
    """Style de texte (même vocabulaire que poc2._controler_style_texte). `color` / `highlightColor` : null = « aucune », convention du contrat existant ; autres propriétés : jamais null."""
    return (_cles(t, _CLES_TEXTE)
            and ("fontFamily" not in t or _police(t["fontFamily"])) and ("fontSizePt" not in t or _nombre(t["fontSizePt"], 1, 4000))
            and all(k not in t or _bool(t[k]) for k in ("bold", "italic", "underline"))
            and all(k not in t or t[k] is None or _couleur(t[k]) for k in ("color", "highlightColor"))
            and ("align" not in t or t["align"] in ("left", "center", "right")))


def _description(d):
    """Apparence de la description seulement : jamais de texte (`text`) ; position et style de texte."""
    return (_cles(d, ("show", "position", "style")) and ("show" not in d or _bool(d["show"])) and ("position" not in d or d["position"] in POSITIONS_TEXTE)
            and ("style" not in d or _texte(d["style"])))


def _etiquettes(d):
    """Apparence des étiquettes seulement : jamais de format (numérique / devise) ni de valeur."""
    return (_cles(d, ("show", "position", "content", "fontSizePt", "color", "lastPointOnly", "hideAll"))
            and all(k not in d or _bool(d[k]) for k in ("show", "lastPointOnly", "hideAll"))
            and ("position" not in d or d["position"] in POSITIONS_ETIQUETTE) and ("content" not in d or d["content"] in CONTENUS_ETIQUETTE)
            and ("fontSizePt" not in d or _nombre(d["fontSizePt"], 1, 4000)) and ("color" not in d or d["color"] is None or _couleur(d["color"])))


def _zone_trace(pa):
    return (_cles(pa, ("background", "opacity", "frameBorder")) and ("background" not in pa or pa["background"] is None or _couleur(pa["background"]))
            and ("opacity" not in pa or _nombre(pa["opacity"], 0, 1))
            and ("frameBorder" not in pa or (_bordure(pa["frameBorder"]) and pa["frameBorder"].get("sides") == {"top": True, "right": True, "bottom": True, "left": True})))   # contour natif : quatre côtés


def _grille_theme(g):
    """Apparence du quadrillage par rôle d'axe (mêmes valeurs que poc2._CLES_GRILLE) SANS fréquence : jamais `every` ni `minor` (réglages métier)."""
    def role(c, extra):
        return (_cles(c, ("color", "widthPt", "dash", "intensity") + extra) and ("show" not in c or _bool(c["show"])) and ("color" not in c or _couleur(c["color"]))
                and ("widthPt" not in c or _nombre(c["widthPt"], 0.25, 6)) and ("dash" not in c or c["dash"] in ("solid", "dash", "dot"))
                and ("intensity" not in c or c["intensity"] in ("full", "medium", "light")))
    return _cles(g, ("value", "category")) and ("value" not in g or role(g["value"], ())) and ("category" not in g or role(g["category"], ("show",)))


def _axe_theme(a):
    """Apparence d'un axe : style de ses libellés seulement ; jamais de bornes, format, titre ni graduations."""
    return _cles(a, ("labelStyle",)) and ("labelStyle" not in a or _texte(a["labelStyle"]))


def _style_graphique_valide(s):
    """P10-15 : fragment de style d'un thème graphique (mêmes règles que ribbon-commands.js › validChartStyle) : apparence seulement.
    Une propriété absente n'est pas une propriété nulle : null est refusé partout, sauf `background` / couleurs de texte (« aucune », contrat existant)."""
    if not _cles(s, _CLES_STYLE_GRAPHIQUE):
        return False
    return (("palette" not in s or (isinstance(s["palette"], list) and 1 <= len(s["palette"]) <= 12 and all(_couleur(c) for c in s["palette"])))
            and ("lineWidthPt" not in s or _nombre(s["lineWidthPt"], 0.5, 12)) and ("markerSizePt" not in s or _nombre(s["markerSizePt"], 1, 20))
            and all(k not in s or _bool(s[k]) for k in ("showMarkers", "showGridlines"))
            and ("background" not in s or s["background"] is None or _couleur(s["background"])) and ("backgroundOpacity" not in s or _nombre(s["backgroundOpacity"], 0, 1))
            and ("frameBorder" not in s or _bordure(s["frameBorder"])) and ("titleStyle" not in s or _texte(s["titleStyle"])) and ("legendStyle" not in s or _texte(s["legendStyle"]))
            and ("plotArea" not in s or _zone_trace(s["plotArea"])) and ("gridlines" not in s or _grille_theme(s["gridlines"]))
            and all(k not in s or _axe_theme(s[k]) for k in ("axisX", "axisY")) and ("gapWidthPct" not in s or _nombre(s["gapWidthPct"], 0, 500))
            and ("fontFamily" not in s or _police(s["fontFamily"])) and ("fontSizePt" not in s or _nombre(s["fontSizePt"], 1, 4000))
            and ("description" not in s or _description(s["description"])) and ("dataLabels" not in s or _etiquettes(s["dataLabels"])))


def _valider_themes_graphiques(liste):
    if not isinstance(liste, list) or len(liste) > 100:
        _invalid("thèmes graphiques : 100 au plus.")
    vus = set()
    for t in liste:
        if not isinstance(t, dict) or set(t) != {"id", "name", "style"} or not isinstance(t["id"], str) or not _ID.fullmatch(t["id"]) or t["id"] in vus:
            _invalid("thème graphique : identifiant invalide ou doublon.")
        vus.add(t["id"])
        if not _nom_valide(t["name"]):
            _invalid("thème graphique : nom de 1 à 80 caractères attendu.")
        if not _style_graphique_valide(t["style"]):
            _invalid(f"thème graphique « {t['id']} » : style invalide (apparence seulement : couleurs #RRGGBB, bornes de taille et d'opacité, aucune valeur nulle, aucun texte, format ni donnée).")


def _normaliser_hex(v):
    if not isinstance(v, str):
        return None
    s = v.strip()
    if s.startswith("#"):
        s = s[1:]
    if len(s) != 6 or not all(ch in "0123456789abcdefABCDEF" for ch in s):
        return None
    return "#" + s.upper()


def _valider_pipette(liste):
    if not isinstance(liste, list) or len(liste) > 100:
        _invalid("palette Pipette : 100 couleurs au plus.")
    vus = set()
    for c in liste:
        if not isinstance(c, str) or not _HEX.fullmatch(c) or c != c.upper():
            _invalid("palette Pipette : couleur #RRGGBB majuscule attendue.")
        if c in vus:
            _invalid("palette Pipette : doublon interdit.")
        vus.add(c)


# P11-33 : palettes de couleurs personnalisées (champ facultatif `customPalettes`, communes à l'instance, indépendantes de toute présentation)
MAX_PALETTES_PERSO = 30
MAX_COULEURS_PALETTE = 100
NOM_PALETTE_MAX = 50
NOMS_RESERVES = {"pipette", "couleurs rapides"}   # palettes intégrées, non renommables ni supprimables


def _cle_nom(nom):
    return nom.strip().casefold()


def _valider_palettes_perso(liste):
    if not isinstance(liste, list) or len(liste) > MAX_PALETTES_PERSO:
        _invalid(f"palettes de couleurs : {MAX_PALETTES_PERSO} au plus.")
    ids, noms = set(), set(NOMS_RESERVES)
    for p in liste:
        if not isinstance(p, dict) or set(p) != {"id", "name", "colors"} or not isinstance(p["id"], str) or not _ID.fullmatch(p["id"]) or p["id"] in ids:
            _invalid("palette de couleurs : identifiant invalide ou doublon.")
        ids.add(p["id"])
        nom = p["name"]
        if not _nom_valide(nom) or len(nom) > NOM_PALETTE_MAX or nom != nom.strip():
            _invalid(f"palette de couleurs : nom de 1 à {NOM_PALETTE_MAX} caractères attendu.")
        if _cle_nom(nom) in noms:
            _invalid("palette de couleurs : nom déjà utilisé (ou réservé).")
        noms.add(_cle_nom(nom))
        _valider_couleurs_palette(p["colors"], "palette de couleurs")


def _valider_couleurs_palette(couleurs, quoi):
    if not isinstance(couleurs, list) or len(couleurs) > MAX_COULEURS_PALETTE:
        _invalid(f"{quoi} : {MAX_COULEURS_PALETTE} couleurs au plus.")
    vus = set()
    for c in couleurs:
        if not isinstance(c, str) or not _HEX.fullmatch(c) or c != c.upper():
            _invalid(f"{quoi} : couleur #RRGGBB majuscule attendue.")
        if c in vus:
            _invalid(f"{quoi} : doublon interdit.")
        vus.add(c)


def validate(catalog):
    if not isinstance(catalog, dict) or set(catalog) - {"chartThemes", "pipette", "customPalettes"} != {"revision", "activePalette", "palettes", "themes"}:   # P10-15 : chartThemes facultatif ; P11-32 : pipette facultative ; P11-33 : customPalettes facultatif
        _invalid("champs inattendus ou manquants.")
    if type(catalog["revision"]) is not int or catalog["revision"] < 0:
        _invalid("révision entière attendue.")
    palettes, themes = catalog["palettes"], catalog["themes"]
    if not isinstance(palettes, list) or not 1 <= len(palettes) <= 32 or not isinstance(themes, list) or len(themes) > 100:
        _invalid("1–32 palettes, 100 thèmes au plus.")
    ids = set()
    for records, kind in [(palettes, "palette"), (themes, "thème")]:
        seen = set()
        for item in records:
            if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not _ID.fullmatch(item["id"]) or item["id"] in seen:
                _invalid(kind + " : identifiant invalide ou doublon.")
            seen.add(item["id"])
            name = item.get("name")
            if not _nom_valide(name):
                _invalid(kind + " : nom de 1 à 80 caractères attendu.")
            if kind == "palette":
                if set(item) != {"id", "name", "colors"} or not isinstance(item["colors"], list) or not 2 <= len(item["colors"]) <= 12:
                    _invalid("palette : 2–12 couleurs attendues.")
                if any(not isinstance(c, str) or not _HEX.fullmatch(c) for c in item["colors"]):
                    _invalid("couleur #RRGGBB attendue.")
                ids.add(item["id"])
            else:
                colors = {"headerBackground", "headerColor", "bodyBackground", "bodyBandBackground", "bodyColor"}
                # P5-04 : taille du texte facultative (1 à 4 000 pt) ; clés d'en-tête et zebra gardées (anciens thèmes), plus appliquées
                if set(item) - {"fontSizePt", "cells"} != {"id", "name", "zebra", *colors} or type(item["zebra"]) is not bool:
                    _invalid("thème : champs ou alternance invalides.")
                if "fontSizePt" in item and (type(item["fontSizePt"]) not in (int, float) or not 1 <= item["fontSizePt"] <= 4000):
                    _invalid("thème : taille de 1 à 4 000 pt attendue.")
                if any(not isinstance(item[c], str) or not _HEX.fullmatch(item[c]) for c in colors):
                    _invalid("thème : couleur #RRGGBB attendue.")
                if "cells" in item:   # P10-14 : styles individuels (facultatif, rétrocompatible)
                    _cellules(item["cells"])
    if "chartThemes" in catalog:   # P10-15 : thèmes graphiques (facultatif)
        _valider_themes_graphiques(catalog["chartThemes"])
    if "pipette" in catalog:   # P11-32 : palette Pipette (facultative, rétrocompatible)
        _valider_pipette(catalog["pipette"])
    if "customPalettes" in catalog:   # P11-33 : palettes personnalisées (facultatif, rétrocompatible)
        _valider_palettes_perso(catalog["customPalettes"])
    if not isinstance(catalog["activePalette"], str) or catalog["activePalette"] not in ids:
        _invalid("palette active inconnue.")
    return copy.deepcopy(catalog)


def lire(settings: Settings):
    with fichiers.verrou(settings.data_dir):
        catalog = fichiers.lire_json(settings.data_dir / "themes.json", _DEFAULT)
        return validate(catalog)


def enregistrer(settings: Settings, catalog, base):
    catalog = validate(catalog)
    if type(base) is not int or catalog["revision"] != base:
        _invalid("révision de base entière requise.")
    with fichiers.verrou(settings.data_dir):
        current = lire(settings)
        if base != current["revision"]:
            raise projets.Conflit("Le catalogue partagé a changé. Rechargez-le avant de réessayer ; aucune modification n’a été enregistrée.")
        if "pipette" not in catalog and "pipette" in current:
            catalog["pipette"] = list(current["pipette"])
        if "customPalettes" not in catalog and "customPalettes" in current:   # P11-33 : un client qui ignore les palettes personnalisées ne les efface jamais
            catalog["customPalettes"] = copy.deepcopy(current["customPalettes"])
        if {k: v for k, v in current.items() if k != "revision"} == {k: v for k, v in catalog.items() if k != "revision"}:
            return current
        catalog["revision"] = base + 1
        fichiers.ecrire_json(settings.data_dir / "themes.json", catalog)
        return copy.deepcopy(catalog)


def ajouter_pipette(settings: Settings, color):
    """P11-32 : ajoute une couleur HEX normalisée à la palette Pipette sous verrou (sans doublon)."""
    hex_color = _normaliser_hex(color)
    if hex_color is None:
        _invalid("couleur #RRGGBB attendue pour la palette Pipette.")
    with fichiers.verrou(settings.data_dir):
        current = lire(settings)
        pipette = list(current.get("pipette") or [])
        if hex_color in pipette:
            return {"catalog": current, "color": hex_color, "duplicate": True}
        if len(pipette) >= 100:
            _invalid("palette Pipette : 100 couleurs au plus.")
        pipette.append(hex_color)
        current["pipette"] = pipette
        current["revision"] = current["revision"] + 1
        fichiers.ecrire_json(settings.data_dir / "themes.json", current)
        return {"catalog": copy.deepcopy(current), "color": hex_color, "duplicate": False}


def supprimer_pipette(settings: Settings, color):
    """P11-32 : supprime une couleur de la palette Pipette sous verrou."""
    hex_color = _normaliser_hex(color)
    if hex_color is None:
        _invalid("couleur #RRGGBB attendue pour la suppression.")
    with fichiers.verrou(settings.data_dir):
        current = lire(settings)
        pipette = list(current.get("pipette") or [])
        if hex_color not in pipette:
            return {"catalog": current, "color": hex_color, "removed": False}
        current["pipette"] = [c for c in pipette if c != hex_color]
        current["revision"] = current["revision"] + 1
        fichiers.ecrire_json(settings.data_dir / "themes.json", current)
        return {"catalog": copy.deepcopy(current), "color": hex_color, "removed": True}


def _couleurs_normalisees(liste, quoi):
    """Codes HEX normalisés (#RRGGBB majuscule) ; un code invalide est refusé, un doublon est ignoré (premier rang conservé)."""
    if not isinstance(liste, list):
        _invalid(f"{quoi} : liste de couleurs attendue.")
    sortie = []
    for c in liste:
        h = _normaliser_hex(c)
        if h is None:
            _invalid(f"{quoi} : couleur #RRGGBB attendue.")
        if h not in sortie:
            sortie.append(h)
    return sortie


def enregistrer_palettes_couleurs(settings: Settings, base, pipette, custom):
    """P11-33 : enregistre en une seule écriture atomique la palette Pipette (suppressions) et les palettes personnalisées éditées dans le gestionnaire.

    `base` = révision du catalogue lue à l'ouverture du gestionnaire : si le catalogue a changé depuis (autre onglet, autre navigateur, nouveau prélèvement),
    `Conflit` est levé et RIEN n'est écrit (aucun écrasement silencieux). N'écrit jamais dans un projet."""
    if type(base) is not int or base < 0:
        _invalid("révision de base entière requise.")
    pip = _couleurs_normalisees(pipette, "palette Pipette")
    if not isinstance(custom, list):
        _invalid("palettes de couleurs : liste attendue.")
    palettes = []
    for p in custom:
        if not isinstance(p, dict) or set(p) != {"id", "name", "colors"} or not isinstance(p["name"], str):
            _invalid("palette de couleurs : id, name et colors attendus.")
        palettes.append({"id": p["id"], "name": p["name"].strip(), "colors": _couleurs_normalisees(p["colors"], "palette de couleurs")})
    _valider_pipette(pip)
    _valider_palettes_perso(palettes)
    with fichiers.verrou(settings.data_dir):
        current = lire(settings)
        if base != current["revision"]:
            raise projets.Conflit("La bibliothèque de palettes a changé (autre onglet ou autre navigateur). Rouvrez le gestionnaire ; aucune modification n’a été enregistrée.")
        if current.get("pipette", []) == pip and current.get("customPalettes", []) == palettes:
            return copy.deepcopy(current)
        current["pipette"] = pip
        current["customPalettes"] = palettes
        current["revision"] = current["revision"] + 1
        fichiers.ecrire_json(settings.data_dir / "themes.json", current)
        return copy.deepcopy(current)
