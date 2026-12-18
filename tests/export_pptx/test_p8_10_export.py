"""P8-10 — export PowerPoint natif d'un tableau compacté (8 - PHASE 8.md, BUG FEATURES N°10). Données synthétiques.
B : cadre réduit conservé, polices réduites à l'export comme dans TRAME (taille × k, jamais sous 2 pt), tableau natif
éditable, valeurs et fusions identiques ; C : police de 2 pt enregistrée puis exportée telle quelle."""
from __future__ import annotations

import copy
import io

from pptx import Presentation
from pptx.oxml.ns import qn

from conftest import fixture_projet, sans_genres
from trame import export_tableaux as X


def exporter(client, enregistrer, projet):
    p = enregistrer(projet)
    rep = client.post(f"/api/projets/{p['projectId']}/export.pptx", json={"revision": p["trame"]["revision"]})
    assert rep.status_code == 200, rep.text
    return p, Presentation(io.BytesIO(rep.content))


def tableau_pptx(prs):
    return next(sh for s in prs.slides for sh in s.shapes if sh.has_table)


def tailles(sh):
    return [int(r.get("sz")) for r in sh._element.iter(qn("a:rPr"))]


def fusions(sh):
    return [(tc.get("gridSpan"), tc.get("rowSpan"), tc.get("hMerge"), tc.get("vMerge")) for tc in sh._element.iter(qn("a:tc"))]


def textes(sh):
    return [[c.text_frame.text for c in r.cells] for r in sh.table.rows]


def premier_tableau(projet):
    return next(e for s in projet["slides"] for e in s["elements"] if e["kind"] == "table")


def test_p8_10b_export_tableau_compacte_polices_reduites_natif(client, enregistrer):
    base = sans_genres(fixture_projet(), "chart")
    t = premier_tableau(base)
    _, prs0 = exporter(client, enregistrer, copy.deepcopy(base))
    sh0 = tableau_pptx(prs0)
    W, H = (base.get("slideSize") or {}).get("widthPt", 960), (base.get("slideSize") or {}).get("heightPt", 540)
    larg = [w / 12700 for w in X.largeurs(t, int(t["layout"]["width"] * W * 12700))]
    besoin = X.hauteurs(t, 0.0, larg, seulement_besoin=True)
    compact = copy.deepcopy(base)
    tc = premier_tableau(compact)
    for f in (0.6, 0.5, 0.45, 0.4, 0.35):   # cadre le plus bas qui reste faisable avec des polices réduites
        tc["layout"]["height"] = round(besoin * f / H, 4)
        aj = X.ajustement(tc, tc["layout"]["height"] * H - 1.5, larg)
        if aj["k"] < 1 and not aj["deborde"]:
            break
    assert aj["k"] < 1 and not aj["deborde"], aj
    _, prs1 = exporter(client, enregistrer, compact)
    sh1 = tableau_pptx(prs1)
    assert abs(sh1.height - int(round(tc["layout"]["height"] * H * 12700))) <= 12700            # cadre conservé (± 1 pt)
    assert abs(sum(r.height for r in sh1.table.rows) - sh1.height) <= 2 * 12700                 # lignes dans le cadre
    assert textes(sh1) == textes(sh0) and fusions(sh1) == fusions(sh0)                         # valeurs et fusions identiques
    t0, t1 = tailles(sh0), tailles(sh1)
    assert len(t0) == len(t1) and all(b < a or a <= 200 for a, b in zip(t0, t1)) and min(t1) >= 200   # réduites, ≥ 2 pt
    assert sh1.has_table and not list(sh1._element.iter(qn("p:pic")))                         # tableau natif, aucune image


def test_p8_10c_export_police_de_2_pt(client, enregistrer):
    base = sans_genres(fixture_projet(), "chart")
    t = premier_tableau(base)
    t["style"]["fontSizePt"] = 2
    for rs in (t["style"].get("cellStyles") or {}).values():
        for cs in rs.values():
            if isinstance(cs, dict) and "fontSizePt" in cs:
                cs["fontSizePt"] = 2
    _, prs = exporter(client, enregistrer, base)
    assert set(tailles(tableau_pptx(prs))) == {200}                                          # 2 pt = sz 200
