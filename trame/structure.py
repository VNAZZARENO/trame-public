"""Structure d'une présentation (contrat poc-2 v1.4, T05.28) : sections, slides masquées, dispositions.

Tous ces champs sont FACULTATIFS : un projet v1.3 (sans eux) reste valide tel quel, sans migration.
- projet  : `sections` [{sectionId, name, startSlideId}], `layouts` [{layoutId, name, origin, background,
            placeholders [{placeholderKey, kind, layout, style, prompt}], decor [Élément]}] ;
- slide   : `hidden` (booléen), `layoutId` ;
- élément : `placeholderKey` (espace réservé de la disposition de sa slide), `decor` (décor de la disposition ou du
            masque, recopié sur la slide), `slideNumber` (zone qui affiche le numéro de sa slide).
Objets nouveaux à clés fermées : une clé inconnue est refusée. Mêmes règles que `contrats.js` (parité).
"""
from __future__ import annotations

import re

from . import poc2

SECTION_CLES = {"sectionId", "name", "startSlideId"}
DISPOSITION_CLES = {"layoutId", "name", "origin", "background", "placeholders", "decor"}
EMPLACEMENT_CLES = {"placeholderKey", "kind", "layout", "style", "prompt"}
ORIGINES = ("pptx", "trame")
GENRES_EMPLACEMENT = ("text", "object")
STYLE_EMPLACEMENT = {"fontFamily", "fontSizePt", "bold", "italic", "underline", "color", "align", "verticalAlign", "background"}
ALIGNEMENTS = ("left", "center", "right", "justify")
ANCRAGES = ("top", "middle", "bottom")
CLE_EMPLACEMENT = re.compile(r"[a-z]+(?:-[0-9]{1,10})?")   # index OOXML : entier 32 bits (jusqu'à 4294967295)
NOM_MAX, CLE_MAX, CONSIGNE_MAX = 120, 40, 500
_CONTROLE = re.compile(r"[\x00-\x1f\x7f]")
EPS = 1e-6


def nom_valide(v) -> bool:
    """Nom d'une ligne : 1 à 120 caractères, sans caractère de contrôle ni espace en tête ou en fin."""
    return isinstance(v, str) and 1 <= len(v) <= NOM_MAX and not _CONTROLE.search(v) and v[0] != " " and v[-1] != " "


def _booleen(v) -> bool:
    return isinstance(v, bool)


def _cadre_valide(d) -> bool:
    if not isinstance(d, dict):
        return False
    valeurs = [d.get(k) for k in ("x", "y", "width", "height")]
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in valeurs):
        return False
    rotation = d.get("rotation", 0)
    if not isinstance(rotation, (int, float)) or isinstance(rotation, bool) or not -360 <= rotation <= 360:
        return False
    x, y, l, h = valeurs
    return 0 < l <= 2 + EPS and 0 < h <= 2 + EPS and x < 1 and y < 1 and x + l > 0 and y + h > 0


def _style_emplacement(style, ou: str, sortie: list) -> None:
    """Style de texte prévu par l'emplacement (appliqué aux zones de texte seulement, même pour un emplacement d'objet :
    l'emplacement « contenu » de PowerPoint reçoit le plus souvent du texte)."""
    if not isinstance(style, dict):
        sortie.append(f"{ou} : style doit être un objet.")
        return
    for cle, v in style.items():
        if cle not in STYLE_EMPLACEMENT:
            sortie.append(f"{ou} : clé de style inconnue « {cle} ».")
        elif cle in ("bold", "italic", "underline") and not _booleen(v):
            sortie.append(f"{ou} : {cle} doit être un booléen.")
        elif cle == "fontSizePt" and not (isinstance(v, (int, float)) and not isinstance(v, bool) and 1 <= v <= 4000):
            sortie.append(f"{ou} : fontSizePt de 1 à 4 000 attendu.")
        elif cle == "fontFamily" and not poc2._police(v):
            sortie.append(f"{ou} : police invalide.")
        elif cle == "color" and not (isinstance(v, str) and poc2.couleur_valide(v)):
            sortie.append(f"{ou} : color #RRGGBB attendue.")
        elif cle == "background" and not poc2.couleur_valide(v):
            sortie.append(f"{ou} : background #RRGGBB ou null attendue.")
        elif cle == "align" and v not in ALIGNEMENTS:
            sortie.append(f"{ou} : alignement inconnu.")
        elif cle == "verticalAlign" and v not in ANCRAGES:
            sortie.append(f"{ou} : ancrage vertical inconnu.")


def _dispositions(projet: dict, sortie: list, controler_element) -> dict:
    """Dispositions valides par identifiant : {layoutId: {placeholderKey: kind}}."""
    if "layouts" not in projet:
        return {}
    liste = projet["layouts"]
    if not isinstance(liste, list):
        sortie.append("layouts doit être un tableau.")
        return {}
    connues: dict = {}
    for d in liste:
        if not isinstance(d, dict):
            sortie.append("Disposition invalide (objet attendu).")
            continue
        lid = d.get("layoutId")
        ou = f"Disposition {lid}"
        for cle in d:
            if cle not in DISPOSITION_CLES:
                sortie.append(f"{ou} : clé inconnue « {cle} ».")
        if not isinstance(lid, str) or not lid:
            sortie.append("Disposition : layoutId manquant.")
            continue
        if lid in connues:
            sortie.append(f"{ou} : layoutId dupliqué.")
        if not nom_valide(d.get("name")):
            sortie.append(f"{ou} : nom de 1 à 120 caractères attendu.")
        if d.get("origin") not in ORIGINES:
            sortie.append(f"{ou} : origin pptx ou trame attendu.")
        if not poc2.couleur_valide(d.get("background")):
            sortie.append(f"{ou} : background #RRGGBB ou null attendue.")
        cles: dict = {}
        emplacements = d.get("placeholders")
        if not isinstance(emplacements, list):
            sortie.append(f"{ou} : placeholders doit être un tableau.")
            emplacements = []
        for e in emplacements:
            if not isinstance(e, dict):
                sortie.append(f"{ou} : emplacement invalide (objet attendu).")
                continue
            cle = e.get("placeholderKey")
            oue = f"{ou}/{cle}"
            for k in e:
                if k not in EMPLACEMENT_CLES:
                    sortie.append(f"{oue} : clé inconnue « {k} ».")
            if not isinstance(cle, str) or len(cle) > CLE_MAX or not CLE_EMPLACEMENT.fullmatch(cle):
                sortie.append(f"{ou} : placeholderKey invalide {cle!r:.40}.")
                continue
            if cle in cles:
                sortie.append(f"{oue} : placeholderKey dupliquée.")
            genre = e.get("kind")
            if genre not in GENRES_EMPLACEMENT:
                sortie.append(f"{oue} : kind text ou object attendu.")
                genre = "object"
            cles[cle] = genre
            if not _cadre_valide(e.get("layout")):
                sortie.append(f"{oue} : layout incomplet ou hors de la slide.")
            _style_emplacement(e.get("style"), oue, sortie)
            consigne = e.get("prompt")
            if not isinstance(consigne, str) or len(consigne) > CONSIGNE_MAX or "\r" in consigne:
                sortie.append(f"{oue} : prompt de 0 à 500 caractères sans « \\r » attendu.")
        decor = d.get("decor")
        if not isinstance(decor, list):
            sortie.append(f"{ou} : decor doit être un tableau.")
            decor = []
        for el in decor:
            if not isinstance(el, dict):
                sortie.append(f"{ou} : élément de décor invalide.")
                continue
            if el.get("decor") is not True:
                sortie.append(f"{ou}/{el.get('elementId')} : un élément du décor porte decor: true.")
            if "placeholderKey" in el:
                sortie.append(f"{ou}/{el.get('elementId')} : un élément du décor n'a pas de placeholderKey.")
            controler_element(el, f"{ou}/{el.get('elementId')}")
        # T05.22 × T05.28 : un connecteur du décor désigne un objet du MÊME décor (aucune référence orpheline)
        poc2.erreurs_connecteurs({"slideId": ou, "elements": decor}, sortie.append)
        connues[lid] = cles
    return connues


def _sections(projet: dict, ordre: dict, sortie: list) -> None:
    if "sections" not in projet:
        return
    liste = projet["sections"]
    if not isinstance(liste, list):
        sortie.append("sections doit être un tableau.")
        return
    vues, departs, rangs = set(), set(), []
    for s in liste:
        if not isinstance(s, dict):
            sortie.append("Section invalide (objet attendu).")
            continue
        sid = s.get("sectionId")
        ou = f"Section {sid}"
        for cle in s:
            if cle not in SECTION_CLES:
                sortie.append(f"{ou} : clé inconnue « {cle} ».")
        if not isinstance(sid, str) or not sid:
            sortie.append("Section : sectionId manquant.")
        elif sid in vues:
            sortie.append(f"{ou} : sectionId dupliqué.")
        vues.add(sid)
        if not nom_valide(s.get("name")):
            sortie.append(f"{ou} : nom de 1 à 120 caractères attendu.")
        depart = s.get("startSlideId")
        if not isinstance(depart, str) or depart not in ordre:
            sortie.append(f"{ou} : slide de départ inconnue {depart!r:.40}.")
            continue
        if depart in departs:
            sortie.append(f"{ou} : slide de départ déjà utilisée par une autre section.")
        departs.add(depart)
        rangs.append(ordre[depart])
    if rangs and rangs != sorted(set(rangs)):
        sortie.append("sections : ordre différent de celui des slides.")
    if rangs and min(rangs) != 0:
        sortie.append("sections : la première section doit commencer à la première slide.")


def erreurs_structure(projet: dict, sortie: list, controler_element) -> None:
    """Ajoute à `sortie` les écarts aux règles v1.4 ; `controler_element(el, ou)` applique les règles d'un élément."""
    dispositions = _dispositions(projet, sortie, controler_element)
    ordre = {}
    for rang, diapo in enumerate(projet.get("slides") or []):
        if not isinstance(diapo, dict):
            continue
        sid = diapo.get("slideId")
        if isinstance(sid, str) and sid not in ordre:
            ordre[sid] = rang
        if "hidden" in diapo and not _booleen(diapo["hidden"]):
            sortie.append(f"{sid} : hidden doit être un booléen.")
        lid = diapo.get("layoutId")
        if "layoutId" in diapo and (not isinstance(lid, str) or lid not in dispositions):
            sortie.append(f"{sid} : layoutId inconnu {lid!r:.40}.")
            lid = None
        emplacements = dispositions.get(lid, {}) if lid else {}
        vues = set()
        for el in diapo.get("elements") or []:
            if not isinstance(el, dict):
                continue
            ou = f"{sid}/{el.get('elementId')}"
            for cle in ("decor", "slideNumber"):
                if cle in el and not _booleen(el[cle]):
                    sortie.append(f"{ou} : {cle} doit être un booléen.")
            if el.get("slideNumber") is True and el.get("kind") != "text":
                sortie.append(f"{ou} : slideNumber réservé aux zones de texte.")
            if "placeholderKey" not in el:
                continue
            cle = el["placeholderKey"]
            if not lid:
                sortie.append(f"{ou} : placeholderKey sans disposition sur la slide.")
            elif cle not in emplacements:
                sortie.append(f"{ou} : placeholderKey inconnue de la disposition {lid} ({cle!r:.40}).")
            elif emplacements[cle] == "text" and el.get("kind") != "text":
                sortie.append(f"{ou} : l'emplacement {cle} attend une zone de texte.")
            if cle in vues:
                sortie.append(f"{ou} : placeholderKey {cle!r:.40} déjà utilisée sur la slide.")
            vues.add(cle)
            if el.get("decor") is True:
                sortie.append(f"{ou} : un élément du décor n'a pas de placeholderKey.")
    _sections(projet, ordre, sortie)
