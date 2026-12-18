"""P8-01 — une forme ou une zone de texte de 1 pixel garde sa dimension à l'export PowerPoint (8 - PHASE 8.md, N°1).

Valeurs du modèle = celles qu'enregistre l'atelier pour 1 px sur une slide 960 × 540 pt : largeur 0,0008, hauteur 0,0014
(plancher d'un pixel porté au pas 1e-4 du modèle). 1 px = 9 525 EMU ; tolérance = un pas du modèle (0,1 pt = 1 270 EMU).
"""
from __future__ import annotations

import io

from pptx import Presentation

from conftest import fixture_projet, sans_genres

PX = 9525          # 1 px en EMU (1/96 po)
PAS = 1270         # 0,1 pt : pas d'arrondi du modèle (1e-4 de la slide)


def test_formes_et_textes_de_un_pixel_exportes(client, enregistrer):
    projet = sans_genres(fixture_projet(), "chart")
    els = {e["elementId"]: e for e in projet["slides"][0]["elements"]}
    els["el-ellipse"]["layout"]["width"] = 0.0008      # forme : 1 px de large
    els["el-texte"]["layout"]["height"] = 0.0014       # zone de texte : 1 px de haut
    els["el-vertical"]["layout"]["width"] = 0.0008     # zone de texte : 1 px de large
    p = enregistrer(projet)
    rep = client.post(f"/api/projets/{p['projectId']}/export.pptx", json={"revision": p["trame"]["revision"]})
    assert rep.status_code == 200, rep.text
    prs = Presentation(io.BytesIO(rep.content))
    W, H = prs.slide_width, prs.slide_height
    tailles = {(s.width, s.height) for s in prs.slides[0].shapes}
    attendus = {
        "el-ellipse": (round(0.0008 * W), round(0.3 * H)),
        "el-texte": (round(0.5 * W), round(0.0014 * H)),
        "el-vertical": (round(0.0008 * W), round(0.6 * H)),
    }
    for eid, (w, h) in attendus.items():
        assert (w, h) in tailles, (eid, (w, h), sorted(tailles))
        petit = min(w, h)
        assert PX <= petit <= PX + PAS, (eid, petit)   # 1 px conservé, jamais remplacé par une taille minimale
