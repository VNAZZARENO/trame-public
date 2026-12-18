"""P9-03 — export PowerPoint natif des bordures de cadre (zones de texte, graphiques) et réimportation.

Décision (12/11, option 1) : quatre côtés = contour natif (a:ln de la zone de texte, a:ln du chartSpace) ;
côtés partiels = une ligne native (p:cxnSp) par côté, groupée avec l'objet (groupe technique, ou groupe TRAME existant :
jamais de groupe imbriqué). Les lignes portent une marque (texte de remplacement) reconnue à l'import : elles reviennent en
style.frameBorder et ne se multiplient pas d'un aller-retour à l'autre. Données synthétiques, pas de LibreOffice.
"""
import io
import math
import os
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient
from lxml import etree
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Pt

from config import Settings
from trame import conversion, projets
from trame_api import creer_app

NS = {"p": "http://schemas.openxmlformats.org/presentationml/2006/main", "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
      "c": "http://schemas.openxmlformats.org/drawingml/2006/chart"}
TOUS = dict.fromkeys(("top", "right", "bottom", "left"), True)


def cotes(*actifs):
    return {c: c in actifs for c in ("top", "right", "bottom", "left")}


CADRES = {
    "A": {"enabled": True, "sides": TOUS, "widthPt": 2, "dash": "dashed", "color": "#C00000"},           # texte, 4 côtés
    "B": {"enabled": True, "sides": cotes("left", "bottom"), "widthPt": 1.5, "dash": "solid", "color": "#12B76A"},   # texte tourné
    "C": {"enabled": True, "sides": TOUS, "widthPt": 1, "dash": "dotted", "color": "#1D2939"},          # graphique, 4 côtés
    "D": {"enabled": True, "sides": cotes("top"), "widthPt": 3, "dash": "solid", "color": "#24528F"},   # graphique, haut seul
    "E": {"enabled": True, "sides": cotes("right"), "widthPt": 1, "dash": "dotted", "color": "#F79009"},  # texte d'un groupe TRAME
    "H": {"enabled": False, "sides": TOUS, "widthPt": 1, "dash": "solid", "color": "#000000"},          # désactivée : rien
}


def reglages(tmp_path):
    r = Settings(data_dir=tmp_path / "data", dataloader_url="http://127.0.0.1:9/api", export_pptx=True)
    (r.data_dir / "images").mkdir(parents=True, exist_ok=True)
    return r


def source(path):
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[6])
    for nom, x, y, rot in (("A", 20, 20, 0), ("B", 260, 20, 30), ("E", 20, 300, 0), ("F", 200, 300, 0), ("H", 500, 300, 0)):
        t = s.shapes.add_textbox(Pt(x), Pt(y), Pt(160), Pt(60))
        t.name, t.text_frame.text, t.rotation = nom, f"Zone {nom}", rot
    d = CategoryChartData()
    d.categories = ["T1", "T2", "T3"]
    d.add_series("Fonds", (1.5, 2.25, 3.5))
    for nom, x in (("C", 20), ("D", 380)):
        g = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Pt(x), Pt(110), Pt(300), Pt(170), d)
        g.name = nom
    prs.save(path)


def par_nom(modele):
    return {e["name"]: e for e in modele["slides"][0]["elements"]}


def exporter(r, modele):
    p = projets.lire(r, projets.creer(r, modele, "P9-03 synthetique")["projectId"])
    rep = TestClient(creer_app(r)).post(f"/api/projets/{p['projectId']}/export.pptx",
                                        json={"revision": p["trame"]["revision"], "confirmations": ["origine-indisponible"]})
    assert rep.status_code == 200, rep.text
    return rep.content


def nom_de(n):
    return n.find(".//p:cNvPr", NS).get("name")


def ln_de(noeud):
    ln = noeud.find("p:spPr/a:ln", NS)
    return int(ln.get("w")), ln.find("a:solidFill/a:srgbClr", NS).get("val"), ln.find("a:prstDash", NS).get("val")


def test_p9_03_export_natif_et_reimport_sans_multiplication(tmp_path):
    r = reglages(tmp_path)
    src = tmp_path / "source.pptx"
    source(src)
    m, _ = conversion.convertir(r, src, None, src.name)
    els = par_nom(m)
    assert all("frameBorder" not in e["style"] for e in els.values())   # source sans contour
    for nom, fb in CADRES.items():
        els[nom]["style"]["frameBorder"] = fb
    els["E"]["groupName"] = els["F"]["groupName"] = "Groupe P9"
    groupe = "grp-p9"
    els["E"]["groupId"] = els["F"]["groupId"] = groupe
    contenu = exporter(r, m)
    preuves = os.environ.get("TRAME_P9_PREUVES")
    if preuves:
        (Path(preuves) / "pptx").mkdir(parents=True, exist_ok=True)
        (Path(preuves) / "pptx" / "P9-03_bordures_cadres.pptx").write_bytes(contenu)
    z = zipfile.ZipFile(io.BytesIO(contenu))
    assert not [n for n in z.namelist() if n.startswith("ppt/media/")]          # aucune image
    arbre = etree.fromstring(z.read("ppt/slides/slide1.xml"))
    racine = arbre.find("p:cSld/p:spTree", NS)

    # A : contour natif de la zone de texte (4 côtés), aucune ligne technique
    a = arbre.xpath("//p:sp[p:nvSpPr/p:cNvPr/@name='A']", namespaces=NS)[0]
    assert ln_de(a) == (25400, "C00000", "dash") and a.getparent() is racine
    # C : contour natif du chartSpace
    graphes = [etree.fromstring(z.read(n)) for n in sorted(z.namelist()) if n.startswith("ppt/charts/chart") and n.endswith(".xml")]
    contours = sorted(((g.find("c:spPr/a:ln", NS).get("w"), (g.find("c:spPr/a:ln/a:prstDash", NS) if g.find("c:spPr/a:ln/a:prstDash", NS) is not None else g).get("val"))
                      for g in graphes), key=str)
    assert contours == sorted([(None, None), ("12700", "sysDot")], key=str)   # D : aucun contour natif (ligne du haut) ; C : 1 pt pointillé
    # B : groupe technique (texte + 2 lignes), lignes sur les bords tournés de 30°
    gb = arbre.xpath("//p:grpSp[p:nvGrpSpPr/p:cNvPr/@name='B (bordures)']", namespaces=NS)[0]
    assert gb.getparent() is racine
    b = gb.find("p:sp", NS)
    lignes_b = gb.findall("p:cxnSp", NS)
    assert nom_de(b) == "B" and len(lignes_b) == 2 and not gb.findall("p:grpSp", NS)
    assert sorted(l.find(".//p:cNvPr", NS).get("descr").split(":")[2] for l in lignes_b) == ["bottom", "left"]
    assert all(ln_de(l) == (19050, "12B76A", "solid") for l in lignes_b)
    xf = b.find("p:spPr/a:xfrm", NS)
    x, y = int(xf.find("a:off", NS).get("x")), int(xf.find("a:off", NS).get("y"))
    cx, cy = int(xf.find("a:ext", NS).get("cx")), int(xf.find("a:ext", NS).get("cy"))
    assert xf.get("rot") == str(30 * 60000)
    cxc, cyc, ang = x + cx / 2, y + cy / 2, math.radians(30)
    tourne = lambda px, py: (cxc + (px - cxc) * math.cos(ang) - (py - cyc) * math.sin(ang), cyc + (px - cxc) * math.sin(ang) + (py - cyc) * math.cos(ang))
    attendus = {"left": [tourne(x, y), tourne(x, y + cy)], "bottom": [tourne(x, y + cy), tourne(x + cx, y + cy)]}
    for l in lignes_b:
        cote = l.find(".//p:cNvPr", NS).get("descr").split(":")[2]
        lx = l.find("p:spPr/a:xfrm", NS)
        ox, oy = int(lx.find("a:off", NS).get("x")), int(lx.find("a:off", NS).get("y"))
        ex, ey = int(lx.find("a:ext", NS).get("cx")), int(lx.find("a:ext", NS).get("cy"))
        fh, fv = lx.get("flipH") == "1", lx.get("flipV") == "1"
        p1 = (ox + (ex if fh else 0), oy + (ey if fv else 0))
        p2 = (ox + (0 if fh else ex), oy + (0 if fv else ey))
        att = attendus[cote]
        assert all(abs(u - v) <= 2 for p, q in zip((p1, p2), att) for u, v in zip(p, q)), (cote, p1, p2, att)
    # D : groupe technique (graphique natif + ligne du haut)
    gd = arbre.xpath("//p:grpSp[p:nvGrpSpPr/p:cNvPr/@name='D (bordures)']", namespaces=NS)[0]
    assert len(gd.findall("p:graphicFrame", NS)) == 1 and len(gd.findall("p:cxnSp", NS)) == 1
    assert ln_de(gd.find("p:cxnSp", NS)) == (38100, "24528F", "solid")
    # E : groupe TRAME existant, la ligne y est ajoutée (aucun groupe imbriqué)
    ge = arbre.xpath("//p:grpSp[p:nvGrpSpPr/p:cNvPr/@name='Groupe P9']", namespaces=NS)[0]
    assert sorted(nom_de(n) for n in ge.findall("p:sp", NS)) == ["E", "F"] and len(ge.findall("p:cxnSp", NS)) == 1
    assert not ge.findall("p:grpSp", NS)
    # H : bordure désactivée = aucun contour, aucune ligne
    h = arbre.xpath("//p:sp[p:nvSpPr/p:cNvPr/@name='H']", namespaces=NS)[0]
    assert h.find("p:spPr/a:ln", NS) is None
    assert len(arbre.findall(".//p:cxnSp", NS)) == 4

    # Réimport puis second aller-retour : bordures rendues au cadre, aucun objet ni ligne en plus
    n_els = len(m["slides"][0]["elements"])
    modele = m
    for cycle in (1, 2):
        out = tmp_path / f"export{cycle}.pptx"
        out.write_bytes(contenu)
        modele, _ = conversion.convertir(r, out, None, out.name)
        re_els = par_nom(modele)
        assert len(modele["slides"][0]["elements"]) == n_els, (cycle, sorted(re_els))
        assert not [n for n in re_els if n and n.startswith("Bordure")]
        for nom in ("A", "B", "C", "D", "E"):
            assert re_els[nom]["style"].get("frameBorder") == CADRES[nom], (cycle, nom, re_els[nom]["style"].get("frameBorder"))
        assert "frameBorder" not in re_els["H"]["style"] and "frameBorder" not in re_els["F"]["style"]
        assert re_els["B"]["layout"]["rotation"] == 30
        assert [e["kind"] for e in modele["slides"][0]["elements"]].count("image") == 0
        contenu = exporter(r, modele)
        arbre2 = etree.fromstring(zipfile.ZipFile(io.BytesIO(contenu)).read("ppt/slides/slide1.xml"))
        assert len(arbre2.findall(".//p:cxnSp", NS)) == 4                     # B 2, D 1, E 1 : jamais plus
        assert not arbre2.findall(".//p:grpSp/p:grpSp", NS)                      # aucun groupe imbriqué
