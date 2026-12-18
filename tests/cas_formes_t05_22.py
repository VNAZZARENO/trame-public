"""Cas communs T05.22 (nouvelles formes, texte dans une forme, connecteurs) : mêmes décisions attendues du navigateur
(contrats.js, validateProject) et du serveur (trame/poc2.py, trame/projets.erreurs).

Utilisés par tests/test_formes_t05_22_serveur.py et tests/contrat_poc2/test_formes_t05_22_contrat.py (parité). Base :
fixture poc2_complet + sur la slide 3 un rectangle avec texte, une ligne, un connecteur attaché (ellipse → rectangle)
et un connecteur libre. Aucune fixture publiée n'est modifiée.
"""
import copy
import json
from pathlib import Path

FIXTURE = json.loads((Path(__file__).parent / "contrat_poc2" / "fixtures" / "poc2_complet.json").read_text(encoding="utf-8"))
NOUVEAUX_TYPES = ["triangle", "rightTriangle", "diamond", "pentagon", "hexagon", "parallelogram", "trapezoid",
                  "arrowRight", "arrowLeft", "arrowUp", "arrowDown", "arrowLeftRight", "arrowUpDown", "chevron", "homePlate"]


def _forme(eid, genre, x, y, w, h, **champs):
    el = {"elementId": eid, "kind": "shape", "name": eid, "description": None,
          "layout": {"x": x, "y": y, "width": w, "height": h, "rotation": 0}, "locked": False,
          "detection": {"detected": False, "origin": "user-inserted"}, "bindings": [],
          "content": {"shapeType": genre}, "style": {"fill": "#DCE6F5", "stroke": "#24528F", "strokeWidthPt": 1}}
    for cle, valeur in champs.items():
        el[cle].update(valeur)
    return el


def _bout(eid=None, site=None, sortie=None, x=0.0, y=0.5):
    return {"elementId": eid, "site": site, "exit": sortie, "x": x, "y": y}


def base():
    p = copy.deepcopy(FIXTURE)
    s3 = p["slides"][2]
    rect = _forme("el-t22-rect", "rect", 0.62, 0.55, 0.2, 0.2,
                  content={"text": "Ligne 1\nLigne 2", "paragraphs": [
                      {"runs": [{"text": "Ligne 1", "style": {}}], "level": 0, "list": None},
                      {"runs": [{"text": "Ligne 2", "style": {"bold": True}}], "level": 0, "list": None}]},
                  style={"fontFamily": None, "fontSizePt": 18, "bold": False, "italic": False, "underline": False,
                         "color": "#101828", "align": "center", "verticalAlign": "middle"})
    ligne = _forme("el-t22-ligne", "line", 0.1, 0.8, 0.3, 0.01, style={"fill": None})
    lien = _forme("el-t22-lien", "connector", 0.7, 0.25, 0.02, 0.3,
                  content={"connector": {"route": "elbow", "start": _bout("el-p2-forme", "bottom", "bottom", 0.5, 0),
                                         "end": _bout("el-t22-rect", "top", "top", 0.5, 1)}},
                  style={"fill": None, "arrowEnd": "triangle"})
    libre = _forme("el-t22-libre", "connector", 0.1, 0.1, 0.2, 0.1,
                   content={"connector": {"route": "straight", "start": _bout(x=0, y=0), "end": _bout(x=1, y=1)}},
                   style={"fill": None})
    s3["elements"] += [rect, ligne, lien, libre]
    return p


def el(p, eid):
    return next(e for s in p["slides"] for e in s["elements"] if e["elementId"] == eid)


def _k(p, eid="el-t22-lien"):
    return el(p, eid)["content"]["connector"]


def _sans_texte(p):
    del el(p, "el-t22-rect")["content"]["paragraphs"]


# (nom, modification du projet de base, valide)
CAS = [(f"type {g}", (lambda g: lambda p: el(p, "el-p2-forme")["content"].update(shapeType=g))(g), True) for g in NOUVEAUX_TYPES] + [
    ("base : texte, connecteurs attaché et libre", lambda p: None, True),
    ("texte sur une forme dessinée", lambda p: el(p, "el-t22-rect")["content"].update(shapeType="arrowRight"), True),
    ("texte avec liste", lambda p: el(p, "el-t22-rect")["content"]["paragraphs"][0].update(list={"type": "bullet"}), True),
    ("police nulle", lambda p: el(p, "el-t22-rect")["style"].update(fontFamily=None), True),
    ("connecteur courbe, flèche au début", lambda p: (_k(p).update(route="curved"), el(p, "el-t22-lien")["style"].update(arrowStart="triangle")), True),
    ("flèche « none » sur un rectangle", lambda p: el(p, "el-t22-rect")["style"].update(arrowEnd="none"), True),
    ("deux connecteurs sur le même objet", lambda p: _k(p, "el-t22-libre")["end"].update(elementId="el-t22-rect", site="left", exit="left"), True),
    ("connecteur attaché à une image", lambda p: _k(p)["start"].update(elementId="el-p2-img-vide"), True),
    ("type inconnu", lambda p: el(p, "el-p2-forme")["content"].update(shapeType="star"), False),
    ("type vide", lambda p: el(p, "el-p2-forme")["content"].update(shapeType=""), False),
    ("type nul", lambda p: el(p, "el-p2-forme")["content"].update(shapeType=None), False),
    ("type à la mauvaise casse", lambda p: el(p, "el-p2-forme")["content"].update(shapeType="Rect"), False),
    ("clé de contenu inconnue", lambda p: el(p, "el-p2-forme")["content"].update(points=[]), False),
    ("texte sur une ligne", lambda p: el(p, "el-t22-ligne")["content"].update(text="x", paragraphs=[{"runs": [{"text": "x", "style": {}}], "level": 0, "list": None}]), False),
    ("texte sur un connecteur", lambda p: el(p, "el-t22-libre")["content"].update(text="x", paragraphs=[{"runs": [{"text": "x", "style": {}}], "level": 0, "list": None}]), False),
    ("texte sans paragraphes", _sans_texte, False),
    ("paragraphes sans texte", lambda p: el(p, "el-t22-rect")["content"].pop("text"), False),
    ("texte qui ne correspond pas aux paragraphes", lambda p: el(p, "el-t22-rect")["content"].update(text="autre"), False),
    ("taille de texte 4001 pt", lambda p: el(p, "el-t22-rect")["style"].update(fontSizePt=4001), False),
    ("alignement « middle »", lambda p: el(p, "el-t22-rect")["style"].update(align="middle"), False),
    ("alignement vertical « center »", lambda p: el(p, "el-t22-rect")["style"].update(verticalAlign="center"), False),
    ("gras « oui »", lambda p: el(p, "el-t22-rect")["style"].update(bold="oui"), False),
    ("police invalide", lambda p: el(p, "el-t22-rect")["style"].update(fontFamily="A<b"), False),
    ("flèche sur un rectangle", lambda p: el(p, "el-t22-rect")["style"].update(arrowEnd="triangle"), False),
    ("pointe inconnue", lambda p: el(p, "el-t22-lien")["style"].update(arrowStart="arrow"), False),
    ("tracé inconnu", lambda p: _k(p).update(route="zigzag"), False),
    ("tracé absent", lambda p: _k(p).pop("route"), False),
    ("connecteur sans extrémités", lambda p: el(p, "el-t22-lien")["content"].pop("connector"), False),
    ("content.connector sur un rectangle", lambda p: el(p, "el-t22-rect")["content"].update(connector=copy.deepcopy(_k(p))), False),
    ("extrémité sans exit", lambda p: _k(p)["start"].pop("exit"), False),
    ("extrémité à clé inconnue", lambda p: _k(p)["start"].update(idx=2), False),
    ("x hors du cadre", lambda p: _k(p)["start"].update(x=1.5), False),
    ("y négatif", lambda p: _k(p)["end"].update(y=-0.1), False),
    ("x en texte", lambda p: _k(p)["start"].update(x="0.5"), False),
    ("extrémité libre avec un site", lambda p: _k(p, "el-t22-libre")["start"].update(site="top"), False),
    ("site inconnu", lambda p: _k(p)["start"].update(site="center"), False),
    ("sortie absente d'une extrémité attachée", lambda p: _k(p)["start"].update(exit=None), False),
    ("identifiant vide", lambda p: _k(p)["start"].update(elementId=""), False),
    ("attaché à lui-même", lambda p: _k(p)["start"].update(elementId="el-t22-lien"), False),
    ("connecteur pivoté", lambda p: el(p, "el-t22-lien")["layout"].update(rotation=30), False),
    ("référence orpheline", lambda p: _k(p)["end"].update(elementId="el-inexistant"), False),
    ("objet d'une autre slide", lambda p: _k(p)["end"].update(elementId="el-p2-tab"), False),
    ("attaché à une ligne", lambda p: _k(p)["end"].update(elementId="el-t22-ligne"), False),
    ("attaché à un connecteur", lambda p: _k(p)["end"].update(elementId="el-t22-libre"), False),
]


def projet(mutation):
    p = base()
    mutation(p)
    return p
