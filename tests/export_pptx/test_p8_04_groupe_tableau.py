"""P8-04 — export PowerPoint d'un groupe mixte (tableau, graphique, forme, texte devant la forme) : groupe natif p:grpSp,
objets natifs éditables, ordre interne conservé. Avant P8-04, un tableau membre d'un groupe faisait échouer l'export
(GroupShapes sans add_table)."""
from __future__ import annotations

import copy
import io
import os

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

from conftest import fixture_projet

from test_export_p624 import exporter


def projet_groupe() -> dict:
    p = fixture_projet()
    s1, s2 = p["slides"][1], p["slides"][2]
    combo = next(e for e in s2["elements"] if e["elementId"] == "el-combo")
    s2["elements"].remove(combo)
    rect = copy.deepcopy(next(e for e in p["slides"][0]["elements"] if e["elementId"] == "el-ellipse"))
    rect.update(elementId="el-p804-rect", name="Rectangle P8-04")
    rect["content"]["shapeType"] = "rect"
    texte = copy.deepcopy(p["slides"][4]["elements"][0])
    texte.update(elementId="el-p804-texte", name="Texte P8-04")
    tableau, tableau2 = s1["elements"]
    tableau["layout"].update(x=0.05, y=0.05, width=0.40, height=0.30)
    combo["layout"].update(x=0.50, y=0.05, width=0.45, height=0.40)
    rect["layout"].update(x=0.05, y=0.40, width=0.30, height=0.15, rotation=0)
    texte["layout"].update(x=0.07, y=0.42, width=0.26, height=0.10, rotation=0)   # devant le rectangle
    s1["elements"] = [tableau, combo, rect, texte, tableau2]
    for e in s1["elements"][:4]:
        e["groupId"] = "grp-p804"
    return p


def test_p8_04_groupe_mixte_natif_ordre_interne(client, enregistrer):
    projet = enregistrer(projet_groupe())
    r = exporter(client, projet)
    assert r.status_code == 200, r.text[:500]
    if os.environ.get("P804_PPTX"):   # recette PowerPoint réelle hors pytest (rapport P8-04)
        with open(os.environ["P804_PPTX"], "wb") as f:
            f.write(r.content)
    slide = Presentation(io.BytesIO(r.content)).slides[1]
    groupes = [sh for sh in slide.shapes if sh.shape_type == MSO_SHAPE_TYPE.GROUP]
    assert len(groupes) == 1
    g = groupes[0]
    membres = list(g.shapes)
    assert len(membres) == 4
    assert membres[0].has_table and membres[1].has_chart                                  # natifs, éditables
    assert membres[2].shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE and membres[3].has_text_frame  # texte au-dessus du rectangle
    hors = [sh for sh in slide.shapes if sh.shape_type != MSO_SHAPE_TYPE.GROUP]
    assert len(hors) == 1 and hors[0].has_table                                           # tableau2 hors du groupe
    # cadre du groupe = enveloppe de ses membres (repère enfant identique : aucune déformation)
    x0 = min(m.left for m in membres); y0 = min(m.top for m in membres)
    x1 = max(m.left + m.width for m in membres); y1 = max(m.top + m.height for m in membres)
    xfrm = g._element.grpSpPr.xfrm
    assert (xfrm.chOff.x, xfrm.chOff.y, xfrm.chExt.cx, xfrm.chExt.cy) == (xfrm.off.x, xfrm.off.y, xfrm.ext.cx, xfrm.ext.cy)
    assert abs(xfrm.off.x - x0) <= 12700 and abs(xfrm.off.y - y0) <= 12700
    assert xfrm.off.x + xfrm.ext.cx >= x1 - 12700 and xfrm.off.y + xfrm.ext.cy >= y1 - 12700
