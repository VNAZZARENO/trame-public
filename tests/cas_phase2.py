"""Cas communs de la phase 2 (réunification) : un projet qui combine les lots T05.6, T05.22, T05.23, T05.24 et T05.28.
Utilisés par tests/test_phase2_interactions_serveur.py et tests/contrat_poc2/test_phase2_interactions_contrat.py."""
import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from cas_formes_t05_22 import base, el  # noqa: E402


def _rect(eid, x, y):
    return {"elementId": eid, "kind": "shape", "name": eid, "description": None,
            "layout": {"x": x, "y": y, "width": 0.1, "height": 0.1, "rotation": 0}, "locked": True, "decor": True,
            "detection": {"detected": False, "origin": "pptx-import"}, "bindings": [],
            "content": {"shapeType": "rect"}, "style": {"fill": "#DCE6F5", "stroke": "#24528F", "strokeWidthPt": 1}}


def _lien(eid, a, b):
    bout = lambda e, s: {"elementId": e, "site": s, "exit": s, "x": 0, "y": 0.5}   # noqa: E731
    return {"elementId": eid, "kind": "shape", "name": eid, "description": None,
            "layout": {"x": 0.2, "y": 0.1, "width": 0.3, "height": 0.05, "rotation": 0}, "locked": True, "decor": True,
            "detection": {"detected": False, "origin": "pptx-import"}, "bindings": [],
            "content": {"shapeType": "connector", "connector": {"route": "straight", "start": bout(a, "right"), "end": bout(b, "left")}},
            "style": {"fill": None, "stroke": "#24528F", "strokeWidthPt": 1, "arrowEnd": "triangle"}}


def sans_src(slides):
    q = copy.deepcopy(slides)
    for s in q:
        for e in s.get("elements", s.get("decor", [])):
            if e["kind"] == "image":
                e["content"]["src"] = bool(e["content"]["src"])
    return q


def projet_complet():
    """Base T05.22 + disposition dont le décor a deux formes reliées + une slide qui l'utilise + texte avancé dans une
    forme (T05.6) + image rognée (T05.24) reliée par un connecteur + contour en tirets (T05.23)."""
    p = base()
    p["layouts"] = [{"layoutId": "lay-decor", "name": "Décor relié", "origin": "pptx", "background": "#FFFFFF", "placeholders": [],
                     "decor": [_rect("el-dA", 0.05, 0.05), _rect("el-dB", 0.6, 0.05), _lien("el-dL", "el-dA", "el-dB")]}]
    s3 = p["slides"][2]
    s3["layoutId"] = "lay-decor"
    rect = el(p, "el-t22-rect")
    rect["content"]["paragraphs"][0]["runs"][0]["style"].update(letterSpacingPt=2, shadow=True, strike=True, highlightColor="#FFF2CC")
    rect["content"]["paragraphs"][1]["lineSpacing"] = {"mode": "exact", "value": 20}
    rect["style"]["strokeDash"] = "dashed"
    el(p, "el-p2-img-donnees")["style"]["crop"] = {"left": 0.1, "top": 0, "right": 0.2, "bottom": 0.05}
    el(p, "el-t22-libre")["content"]["connector"]["end"].update(elementId="el-p2-img-donnees", site="left", exit="left")
    return p
