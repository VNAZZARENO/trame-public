"""Génère les fixtures communes du contrat poc-2 v1.4 (T05.28 : sections, slides masquées, dispositions).

Usage : python tests/contrat_poc2/generer_structure_v14.py
Écrit tests/contrat_poc2/fixtures_v14/structure_v14.json : un projet de base VALIDE qui utilise toutes les nouvelles
propriétés, et des cas invalides (une règle chacun) décrits par des opérations sur ce projet. Le test
test_structure_v14.py exige que le navigateur (contrats.js) ET le serveur (trame/structure.py) refusent chaque cas.
Données 100 % synthétiques.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trame import poc2  # noqa: E402

SORTIE = Path(__file__).resolve().parent / "fixtures_v14" / "structure_v14.json"
IMG = "api/images/0123456789abcdef01234567.png"


def cadre(x, y, w, h):
    return {"x": x, "y": y, "width": w, "height": h, "rotation": 0}


def style_texte(taille=18, **extra):
    st = {"fontFamily": "Calibri", "fontSizePt": taille, "bold": False, "italic": False, "underline": False,
          "color": "#101828", "align": "left", "verticalAlign": "top", "background": None}
    st.update(extra)
    return st


def element(eid, kind, nom, lay, content, style, **extra):
    el = {"elementId": eid, "kind": kind, "name": nom, "description": None, "layout": lay, "locked": False,
          "detection": {"detected": False, "origin": "pptx-import"}, "bindings": [], "content": content, "style": style}
    el.update(extra)
    return el


def texte(eid, nom, lay, txt, **extra):
    return element(eid, "text", nom, lay, {"text": txt, "paragraphs": poc2.paragraphes(txt.split("\n"))}, style_texte(), **extra)


def bandeau(eid):
    return element(eid, "shape", "Masque — bandeau", cadre(0, 0.92, 1, 0.08), {"shapeType": "rect"},
                   {"fill": "#1D4274", "stroke": None, "strokeWidthPt": 0}, locked=True, decor=True)


TITRE = {"placeholderKey": "title-0", "kind": "text", "layout": cadre(0.05, 0.05, 0.9, 0.13),
         "style": {"fontFamily": "Calibri", "fontSizePt": 32, "bold": True, "color": "#101828", "align": "left",
                   "verticalAlign": "middle", "background": None},
         "prompt": "Cliquez pour ajouter un titre"}
CORPS = {"placeholderKey": "body-1", "kind": "text", "layout": cadre(0.05, 0.22, 0.9, 0.66),
         "style": {"fontSizePt": 18}, "prompt": "Cliquez pour ajouter du texte"}
IMAGE = {"placeholderKey": "picture-2", "kind": "object", "layout": cadre(0.6, 0.22, 0.35, 0.5), "style": {}, "prompt": ""}

BASE = {
    "schemaVersion": "poc-2", "projectId": "prj-v14base", "name": "Structure v1.4", "isMock": True,
    "sourceKind": "import", "importedFileName": "structure.pptx", "createdBy": None,
    "createdAt": "2026-10-21T09:00:00Z", "updatedAt": "2026-10-21T09:00:00Z", "generatedAt": None,
    "slideSize": {"aspectRatio": "16:9", "widthPt": 960, "heightPt": 540},
    "layouts": [
        {"layoutId": "lay-titre", "name": "Titre et contenu", "origin": "pptx", "background": "#FFFFFF",
         "placeholders": [TITRE, CORPS, IMAGE], "decor": [bandeau("el-decor-modele")]},
        {"layoutId": "lay-vierge", "name": "Vierge", "origin": "trame", "background": None, "placeholders": [], "decor": []},
    ],
    "sections": [
        {"sectionId": "sec-a", "name": "Introduction", "startSlideId": "sld-1"},
        {"sectionId": "sec-b", "name": "Marchés", "startSlideId": "sld-3"},
    ],
    "slides": [
        {"slideId": "sld-1", "name": "Titre", "background": "#FFFFFF", "layoutId": "lay-titre", "elements": [
            bandeau("el-1"),
            texte("el-2", "Numéro", cadre(0.9, 0.94, 0.05, 0.04), "1", locked=True, decor=True, slideNumber=True),
            texte("el-3", "Titre", cadre(0.05, 0.05, 0.9, 0.13), "Synthèse", placeholderKey="title-0")]},
        {"slideId": "sld-2", "name": "Masquée", "background": "#FFFFFF", "layoutId": "lay-titre", "hidden": True, "elements": [
            texte("el-4", "Corps", cadre(0.1, 0.3, 0.5, 0.5), "Texte déplacé", placeholderKey="body-1"),
            element("el-5", "image", "Image", cadre(0.6, 0.22, 0.35, 0.5), {"src": IMG, "alt": "", "fileName": None},
                    {"objectFit": "contain"}, placeholderKey="picture-2")]},
        {"slideId": "sld-3", "name": "Ancienne slide", "background": "#FFFFFF", "elements": [
            texte("el-6", "Libre", cadre(0.1, 0.1, 0.5, 0.2), "Sans disposition")]},
        {"slideId": "sld-4", "name": None, "background": None, "layoutId": "lay-vierge", "hidden": False, "elements": []},
    ],
}


def cas(nom, regle, fragment, *ops):
    return {"nom": nom, "regle": regle, "fragment": fragment, "operations": [list(o) for o in ops]}


S, L, SL = ["sections"], ["layouts", 0], ["slides"]
CAS = [
    cas("sections n'est pas un tableau", "S1", "sections doit être un tableau", ("set", S, {"a": 1})),
    cas("sectionId dupliqué", "S2", "sectionId dupliqué", ("set", S + [1, "sectionId"], "sec-a")),
    cas("sectionId manquant", "S2", "sectionId manquant", ("del", S + [1, "sectionId"])),
    cas("nom de section vide", "S3", "nom de 1 à 120 caractères", ("set", S + [0, "name"], "")),
    cas("nom de section avec espace final", "S3", "nom de 1 à 120 caractères", ("set", S + [0, "name"], "Intro ")),
    cas("nom de section de 121 caractères", "S3", "nom de 1 à 120 caractères", ("set", S + [0, "name"], "x" * 121)),
    cas("nom de section avec tabulation", "S3", "nom de 1 à 120 caractères", ("set", S + [0, "name"], "A\tB")),
    cas("slide de départ inconnue", "S4", "slide de départ inconnue", ("set", S + [1, "startSlideId"], "sld-x")),
    cas("slide de départ partagée", "S4", "slide de départ déjà utilisée", ("set", S + [1, "startSlideId"], "sld-1")),
    cas("sections dans le désordre", "S5", "ordre différent de celui des slides",
        ("set", S, [{"sectionId": "sec-b", "name": "B", "startSlideId": "sld-3"}, {"sectionId": "sec-a", "name": "A", "startSlideId": "sld-1"}])),
    cas("première section après la slide 1", "S6", "la première section doit commencer à la première slide",
        ("set", S, [{"sectionId": "sec-b", "name": "B", "startSlideId": "sld-3"}])),
    cas("clé inconnue dans une section", "S7", "clé inconnue « collapsed »", ("set", S + [0, "collapsed"], True)),
    cas("hidden n'est pas un booléen", "H1", "hidden doit être un booléen", ("set", SL + [1, "hidden"], "oui")),
    cas("layouts n'est pas un tableau", "L1", "layouts doit être un tableau", ("set", ["layouts"], {})),
    cas("layoutId dupliqué", "L1", "layoutId dupliqué", ("set", ["layouts", 1, "layoutId"], "lay-titre")),
    cas("layoutId manquant", "L1", "layoutId manquant", ("del", ["layouts", 1, "layoutId"])),
    cas("nom de disposition vide", "L1", "nom de 1 à 120 caractères", ("set", L + ["name"], "")),
    cas("origine inconnue", "L1", "origin pptx ou trame", ("set", L + ["origin"], "word")),
    cas("fond de disposition invalide", "L1", "background #RRGGBB ou null", ("set", L + ["background"], "red")),
    cas("clé inconnue dans une disposition", "L1", "clé inconnue « theme »", ("set", L + ["theme"], "x")),
    cas("placeholderKey mal formée", "L2", "placeholderKey invalide", ("set", L + ["placeholders", 1, "placeholderKey"], "Body 1")),
    cas("index d'emplacement au-delà de 32 bits", "L2", "placeholderKey invalide", ("set", L + ["placeholders", 1, "placeholderKey"], "body-42949672950")),
    cas("placeholderKey dupliquée", "L2", "placeholderKey dupliquée", ("set", L + ["placeholders", 1, "placeholderKey"], "title-0")),
    cas("kind d'emplacement inconnu", "L2", "kind text ou object", ("set", L + ["placeholders", 1, "kind"], "chart")),
    cas("cadre d'emplacement hors slide", "L2", "layout incomplet ou hors de la slide", ("set", L + ["placeholders", 1, "layout", "x"], 1.5)),
    cas("clé de style inconnue", "L2", "clé de style inconnue « shadow »", ("set", L + ["placeholders", 0, "style", "shadow"], True)),
    cas("style d'emplacement qui n'est pas un objet", "L2", "style doit être un objet", ("set", L + ["placeholders", 2, "style"], "gras")),
    cas("couleur d'emplacement invalide", "L2", "color #RRGGBB", ("set", L + ["placeholders", 0, "style", "color"], "bleu")),
    cas("taille de police d'emplacement nulle", "L2", "fontSizePt de 1 à 4 000", ("set", L + ["placeholders", 0, "style", "fontSizePt"], 0)),
    cas("consigne avec retour chariot", "L2", "prompt de 0 à 500 caractères", ("set", L + ["placeholders", 0, "prompt"], "a\rb")),
    cas("consigne absente", "L2", "prompt de 0 à 500 caractères", ("del", L + ["placeholders", 0, "prompt"])),
    cas("clé inconnue dans un emplacement", "L2", "clé inconnue « idx »", ("set", L + ["placeholders", 0, "idx"], 0)),
    cas("decor n'est pas un tableau", "L2", "decor doit être un tableau", ("set", L + ["decor"], None)),
    cas("élément du décor sans decor: true", "L2", "un élément du décor porte decor: true", ("del", L + ["decor", 0, "decor"])),
    cas("élément du décor avec placeholderKey", "L2", "un élément du décor n'a pas de placeholderKey", ("set", L + ["decor", 0, "placeholderKey"], "title-0")),
    cas("identifiant du décor déjà pris par une slide", "L2", "dupliqué", ("set", L + ["decor", 0, "elementId"], "el-1")),
    cas("élément du décor invalide", "L2", "couleur", ("set", L + ["decor", 0, "style", "fill"], "url(x)")),
    cas("layoutId de slide inconnu", "L3", "layoutId inconnu", ("set", SL + [3, "layoutId"], "lay-absente")),
    cas("placeholderKey sur une slide sans disposition", "L4", "placeholderKey sans disposition", ("set", SL + [2, "elements", 0, "placeholderKey"], "title-0")),
    cas("placeholderKey inconnue de la disposition", "L4", "placeholderKey inconnue de la disposition", ("set", SL + [0, "elements", 2, "placeholderKey"], "footer-9")),
    cas("emplacement de texte occupé par une image", "L4", "attend une zone de texte", ("set", SL + [1, "elements", 1, "placeholderKey"], "body-1"),
        ("del", SL + [1, "elements", 0, "placeholderKey"])),
    cas("placeholderKey utilisée deux fois sur une slide", "L4", "déjà utilisée sur la slide", ("set", SL + [1, "elements", 0, "placeholderKey"], "picture-2")),
    cas("élément de décor sur un emplacement", "L4", "un élément du décor n'a pas de placeholderKey", ("set", SL + [0, "elements", 0, "placeholderKey"], "body-1")),
    cas("decor n'est pas un booléen", "E1", "decor doit être un booléen", ("set", SL + [0, "elements", 0, "decor"], 1)),
    cas("slideNumber n'est pas un booléen", "E1", "slideNumber doit être un booléen", ("set", SL + [0, "elements", 1, "slideNumber"], "oui")),
    cas("slideNumber sur une forme", "E1", "slideNumber réservé aux zones de texte", ("set", SL + [0, "elements", 0, "slideNumber"], True)),
]

if __name__ == "__main__":
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    donnees = {"description": "Contrat poc-2 v1.4 (T05.28) : base valide et cas refusés par le navigateur ET le serveur.",
               "mode_d_emploi": "operations = [[\"set\", chemin, valeur] | [\"del\", chemin]], appliquées dans l'ordre sur une copie de base.",
               "base": BASE, "cas": CAS}
    SORTIE.write_bytes(json.dumps(donnees, ensure_ascii=False, indent=1).encode("utf-8"))
    print(SORTIE, len(CAS), "cas")
