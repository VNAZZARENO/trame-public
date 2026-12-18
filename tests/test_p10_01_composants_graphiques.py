"""P10-03 / P10-04 / P10-05 — contrat des composants internes d'un graphique, export PowerPoint natif et réimport.

Contrat additif (arbitrages du 17/11) : style.layout (fractions de la Chart Area, c:manualLayout en mode edge ;
Plot Area = zone intérieure), style.backgroundOpacity, style.plotArea { background, opacity, frameBorder (quatre côtés) }.
Vérifications : parité des validateurs JS et Python sur les mêmes cas ; OOXML réel du PPTX (graphiques natifs, aucune
image, aucune ligne ajoutée pour la Plot Area, manualLayout, a:alpha, a:ln) ; réimport des fonds, opacités et contours.
Données synthétiques uniquement (aucun dossier data/ réel, aucun LibreOffice).
"""
import copy
import io
import json
import os
import subprocess
import zipfile
from pathlib import Path

import playwright
from fastapi.testclient import TestClient
from lxml import etree
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Pt

from config import Settings
from trame import conversion, projets
from trame import export_graphiques as EG
from trame_api import creer_app
import sys

RACINE = Path(__file__).resolve().parents[1]
NS = {"p": "http://schemas.openxmlformats.org/presentationml/2006/main", "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
      "c": "http://schemas.openxmlformats.org/drawingml/2006/chart"}
TOUS = dict.fromkeys(("top", "right", "bottom", "left"), True)


def reglages(tmp_path):
    r = Settings(data_dir=tmp_path / "data", dataloader_url="http://127.0.0.1:9/api", export_pptx=True)
    (r.data_dir / "images").mkdir(parents=True, exist_ok=True)
    return r


def source(path):
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[6])
    d = CategoryChartData()
    d.categories = ["T1", "T2", "T3", "T4"]
    d.add_series("Fonds A", (1.5, 2.25, 3.5, 2.0))
    d.add_series("Fonds B", (1.0, 1.75, 2.5, 3.0))
    for nom, genre, x, y in (("COL", XL_CHART_TYPE.COLUMN_CLUSTERED, 20, 20), ("LIG", XL_CHART_TYPE.LINE, 360, 20),
                             ("BAR", XL_CHART_TYPE.BAR_CLUSTERED, 20, 280), ("AIR", XL_CHART_TYPE.AREA, 360, 280)):
        g = s.shapes.add_chart(genre, Pt(x), Pt(y), Pt(320), Pt(220), d)
        g.name = nom
    p = CategoryChartData()
    p.categories = ["Actions", "Obligations", "Monétaire"]
    p.add_series("Poids", (50, 30, 20))
    g = s.shapes.add_chart(XL_CHART_TYPE.PIE, Pt(700), Pt(20), Pt(240), Pt(220), p)
    g.name = "CAM"
    prs.save(path)


def par_nom(modele):
    return {e["name"]: e for e in modele["slides"][0]["elements"]}


ZONES = {"background": "#DDEBF7", "opacity": 0.6,
         "frameBorder": {"enabled": True, "sides": TOUS, "widthPt": 1.5, "dash": "dashed", "color": "#1D4274"}}
# légende assez grande pour ses deux entrées (police importée de 18 pt) : cadre exporté inchangé (D1 : test dédié plus bas)
DISPO = {"plot": {"x": 0.12, "y": 0.18, "w": 0.7, "h": 0.6}, "legend": {"x": 0.36, "y": 0.85, "w": 0.62, "h": 0.13},
         "title": {"x": 0.3, "y": 0.02}, "axisTitleX": {"x": 0.4, "y": 0.8}, "axisTitleY": {"x": 0.01, "y": 0.3}}


def personnaliser(el, dispo=True):
    st = el["style"]
    st.update(title="Titre " + el["name"], showTitle=True, showLegend=True, legendPosition="bottom", background="#FFFFFF", backgroundOpacity=0.8,
              plotArea=copy.deepcopy(ZONES))
    st.setdefault("axisX", {}).update(show=True, title="Axe X")
    st.setdefault("axisY", {}).update(show=True, title="Axe Y")
    if dispo:
        st["layout"] = copy.deepcopy(DISPO)


def exporter(r, modele):
    p = projets.lire(r, projets.creer(r, modele, "P10 synthetique")["projectId"])
    rep = TestClient(creer_app(r)).post(f"/api/projets/{p['projectId']}/export.pptx",
                                        json={"revision": p["trame"]["revision"], "confirmations": ["origine-indisponible"]})
    assert rep.status_code == 200, rep.text
    return rep.content


def graphes_xml(z):
    """{nom de l'objet : racine XML du graphique} par les relations de la slide."""
    slide = etree.fromstring(z.read("ppt/slides/slide1.xml"))
    rels = etree.fromstring(z.read("ppt/slides/_rels/slide1.xml.rels"))
    cible = {r.get("Id"): r.get("Target") for r in rels}
    out = {}
    for gf in slide.iter("{%s}graphicFrame" % NS["p"]):
        ch = gf.find(".//c:chart", NS)
        if ch is None:
            continue
        rid = ch.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
        chemin = "ppt/" + cible[rid].replace("../", "")
        out[gf.find(".//p:cNvPr", NS).get("name")] = etree.fromstring(z.read(chemin))
    return slide, out


def manuel(noeud):
    ml = noeud.find("c:layout/c:manualLayout", NS)
    if ml is None:
        return None
    return {etree.QName(n).localname: n.get("val") for n in ml}


def test_p10_contrat_parite_js_python(tmp_path):
    r = reglages(tmp_path)
    src = tmp_path / "source.pptx"
    source(src)
    m, _ = conversion.convertir(r, src, None, src.name)
    base = par_nom(m)["COL"]
    cas = []

    def ajouter(nom, mut, attendu):
        el = copy.deepcopy(base)
        mut(el["style"])
        cas.append({"nom": nom, "el": el, "attendu": attendu})

    ajouter("aucune nouvelle clé", lambda st: None, True)
    ajouter("tout valide", lambda st: st.update(layout=copy.deepcopy(DISPO), background="#FFFFFF", backgroundOpacity=0.5, plotArea=copy.deepcopy(ZONES)), True)
    ajouter("plot hors cadre", lambda st: st.update(layout={"plot": {"x": 0.5, "y": 0.1, "w": 0.6, "h": 0.5}}), False)
    ajouter("plot w nul", lambda st: st.update(layout={"plot": {"x": 0.1, "y": 0.1, "w": 0, "h": 0.5}}), False)
    ajouter("titre avec w", lambda st: st.update(layout={"title": {"x": 0.1, "y": 0.1, "w": 0.2}}), False)
    ajouter("légende sans h", lambda st: st.update(layout={"legend": {"x": 0.1, "y": 0.1, "w": 0.2}}), False)
    ajouter("clé de layout inconnue", lambda st: st.update(layout={"labels": {"x": 0.1, "y": 0.1}}), False)
    ajouter("opacité > 1", lambda st: st.update(backgroundOpacity=1.2), False)
    ajouter("plotArea opacité < 0", lambda st: st.update(plotArea={"background": "#FFFFFF", "opacity": -0.2}), False)
    ajouter("plotArea fond invalide", lambda st: st.update(plotArea={"background": "bleu"}), False)
    ajouter("plotArea contour partiel", lambda st: st.update(plotArea={"frameBorder": dict(ZONES["frameBorder"], sides=dict(TOUS, top=False))}), False)
    ajouter("plotArea clé inconnue", lambda st: st.update(plotArea={"shadow": True}), False)
    ajouter("plotArea sans fond (opacité gardée)", lambda st: st.update(plotArea={"opacity": 0.5}), True)

    def statut_python(el):
        projet = copy.deepcopy(m)
        projet["slides"][0]["elements"] = [el]
        return not [e for e in projets.erreurs(projet) if "style" in e]

    fichier = tmp_path / "cas.json"
    fichier.write_text(json.dumps([{**c, "projet": dict(m, slides=[dict(m["slides"][0], elements=[c["el"]])])} for c in cas]), encoding="utf-8")
    script = tmp_path / "parite.js"
    script.write_text(
        "global.window = global; global.DeckMaker = {};\n"
        f"require({json.dumps(str(RACINE / 'static/js/atelier/contrats.js'))});\n"
        "const cas = JSON.parse(require('fs').readFileSync(process.argv[2], 'utf8'));\n"
        "console.log(JSON.stringify(cas.map(c => { const v = DeckMaker.utils.validateProject(c.projet);"
        " return v.ok || !v.errors.some(e => e.indexOf('style') !== -1); })));\n", encoding="utf-8")
    node = Path(playwright.__file__).parent / "driver" / ("node.exe" if sys.platform == "win32" else "node")
    sortie = subprocess.run([str(node), str(script), str(fichier)], capture_output=True, text=True, check=True).stdout
    js = json.loads(sortie)
    for c, ok_js in zip(cas, js):
        ok_py = statut_python(c["el"])
        assert ok_py == c["attendu"], ("Python", c["nom"])
        assert ok_js == c["attendu"], ("JS", c["nom"])


def test_p10_export_natif_et_reimport(tmp_path):
    r = reglages(tmp_path)
    src = tmp_path / "source.pptx"
    source(src)
    m, _ = conversion.convertir(r, src, None, src.name)
    els = par_nom(m)
    for nom in ("COL", "LIG", "BAR"):
        personnaliser(els[nom])
    personnaliser(els["CAM"], dispo=False)
    els["CAM"]["style"]["layout"] = {"plot": {"x": 0.1, "y": 0.15, "w": 0.6, "h": 0.6}}
    els["CAM"]["style"]["sliceStyles"][els["CAM"]["content"]["slices"][1]["sliceKey"]]["color"] = "#00A86B"
    els["COL"]["style"]["seriesStyles"]["s2"]["color"] = "#C00000"
    avant = copy.deepcopy(els["AIR"])   # AIR : aucune personnalisation (référence « ancien graphique »)
    contenu = exporter(r, m)
    preuves = os.environ.get("TRAME_P10_PREUVES")
    if preuves:   # preuve PPTX du contre-audit (hors dépôt)
        (Path(preuves) / "pptx").mkdir(parents=True, exist_ok=True)
        (Path(preuves) / "pptx" / "P10_composants_graphiques.pptx").write_bytes(contenu)
    z = zipfile.ZipFile(io.BytesIO(contenu))
    assert not [n for n in z.namelist() if n.startswith("ppt/media/")]   # aucune image : graphiques natifs
    slide, graphes = graphes_xml(z)
    assert sorted(graphes) == ["AIR", "BAR", "CAM", "COL", "LIG"]
    assert not slide.findall(".//p:cxnSp", NS)   # aucune ligne ajoutée (ni Plot Area, ni cadre partiel)
    for nom in ("COL", "LIG", "BAR"):
        g = graphes[nom]
        pa = g.find("c:chart/c:plotArea", NS)
        ml = manuel(pa)
        assert ml == {"layoutTarget": "inner", "xMode": "edge", "yMode": "edge", "x": "0.12", "y": "0.18", "w": "0.7", "h": "0.6"}, (nom, ml)
        sp = pa.find("c:spPr", NS)
        assert sp.find("a:solidFill/a:srgbClr", NS).get("val") == "DDEBF7"
        assert sp.find("a:solidFill/a:srgbClr/a:alpha", NS).get("val") == "60000"
        ln = sp.find("a:ln", NS)
        assert ln.get("w") == "19050" and ln.find("a:solidFill/a:srgbClr", NS).get("val") == "1D4274" and ln.find("a:prstDash", NS).get("val") == "dash"
        cs = g.find("c:spPr", NS)
        assert cs.find("a:solidFill/a:srgbClr", NS).get("val") == "FFFFFF" and cs.find("a:solidFill/a:srgbClr/a:alpha", NS).get("val") == "80000"
        titre = manuel(g.find("c:chart/c:title", NS))
        assert titre and titre["x"] == "0.3" and titre["y"] == "0.02" and titre["xMode"] == "edge" and "w" not in titre
        leg = manuel(g.find("c:chart/c:legend", NS))
        assert leg == {"xMode": "edge", "yMode": "edge", "x": "0.36", "y": "0.85", "w": "0.62", "h": "0.13"}, (nom, leg)
        titres_axes = {}
        for ax in pa.findall("c:catAx", NS) + pa.findall("c:valAx", NS):
            t = ax.find("c:title", NS)
            if t is not None:
                titres_axes["".join(t.itertext()).strip()] = manuel(t)
        # D2 : boîte entière dans le graphique ; barres : titre X VERTICAL (boîte haute) → y borné à 1 − h/H
        yx = 0.8 if nom != "BAR" else round(1 - EG.boite_titre("Axe X", 18 * 1.05, True, 320, 220)[1] / 220, 5)
        assert titres_axes["Axe X"]["x"] == "0.4" and abs(float(titres_axes["Axe X"]["y"]) - yx) < 1e-4, (nom, titres_axes)
        assert titres_axes["Axe Y"]["x"] == "0.01" and titres_axes["Axe Y"]["y"] == "0.3", (nom, titres_axes)
    couleurs = [s.find("c:spPr/a:solidFill/a:srgbClr", NS).get("val") for s in graphes["COL"].iter("{%s}ser" % NS["c"])]
    assert couleurs[1] == "C00000"   # couleur de la série visée seulement
    cam = graphes["CAM"].find("c:chart/c:plotArea", NS)
    assert manuel(cam)["x"] == "0.1" and manuel(cam)["w"] == "0.6"
    parts = [d.find("c:spPr/a:solidFill/a:srgbClr", NS).get("val") for d in cam.iter("{%s}dPt" % NS["c"])]
    assert parts[1] == "00A86B"
    # graphique sans personnalisation : Plot Area sans remplissage ni contour, pas de position manuelle (inchangé)
    air = graphes["AIR"].find("c:chart/c:plotArea", NS)
    assert manuel(air) is None and air.find("c:spPr/a:noFill", NS) is not None and air.find("c:spPr/a:ln/a:noFill", NS) is not None

    # réimport : fonds, opacités et contour de la Plot Area repris ; D8 : positions manuelles reprises telles qu'exportées
    # (titres d'axes : non importés par TRAME, donc leurs positions non plus — limite documentée)
    out = tmp_path / "export.pptx"
    out.write_bytes(contenu)
    m2, _ = conversion.convertir(r, out, None, out.name)
    e2 = par_nom(m2)
    for nom in ("COL", "LIG", "BAR", "CAM"):
        st = e2[nom]["style"]
        assert st["background"] == "#FFFFFF" and st["backgroundOpacity"] == 0.8, nom
        assert st["plotArea"] == {"background": "#DDEBF7", "opacity": 0.6,
                                  "frameBorder": {"widthPt": 1.5, "color": "#1D4274", "dash": "dashed", "enabled": True, "sides": TOUS}}, (nom, st["plotArea"])
        attendu = {"plot": {"x": 0.1, "y": 0.15, "w": 0.6, "h": 0.6}} if nom == "CAM" else {k: v for k, v in DISPO.items() if k in ("plot", "legend", "title")}
        assert st["layout"] == attendu, (nom, st.get("layout"))
    assert "plotArea" not in e2["AIR"]["style"] and "backgroundOpacity" not in e2["AIR"]["style"]
    assert "layout" not in e2["AIR"]["style"]   # D8 : ancien graphique exporté automatiquement → disposition automatique
    assert not projets.erreurs(m2)
    assert avant["style"] == els["AIR"]["style"]


NODE = Path(playwright.__file__).parent / "driver" / ("node.exe" if sys.platform == "win32" else "node")


def test_p10_d1_d2_parite_js_python_legende_et_titres(tmp_path):
    """D1 / D2 : les calculs du Workspace (chart-render.js, vrai fichier) et de l'export (Python) donnent les mêmes cadres."""
    items = lambda noms, ligne=False: [{"name": n, "swatch": "line" if ligne else "rect"} for n in noms]
    cas = [
        ("deux séries, cadre trop bas", items(["Fonds A", "Fonds B"]), 11, "bottom", (40, 200, 200, 10.8), 320, 216),
        ("six noms longs, très étroit", items([f"Fonds au nom assez long {i}" for i in range(6)]), 11, "bottom", (10, 10, 30, 20), 320, 216),
        ("verticale, trop étroite", items(["Série 1", "Série 2", "Série 3"]), 11, "right", (250, 20, 20, 15), 320, 216),
        ("courbes, près du bord", items(["A", "B"], True), 14, "top", (300, 210, 40, 10), 320, 216),
        ("douze entrées, hauteur maximale", items([f"Part {i}" for i in range(12)]), 18, "left", (0, 0, 10, 10), 240, 200),
    ]
    script = tmp_path / "fit.js"
    script.write_text(
        "global.window = global; global.DeckMaker = {};\n"
        f"require({json.dumps(str(RACINE / 'static/js/atelier/contrats.js'))}); require({json.dumps(str(RACINE / 'static/js/atelier/chart-render.js'))});\n"
        "const Ch = DeckMaker.workspace.charts, cas = JSON.parse(require('fs').readFileSync(process.argv[2], 'utf8'));\n"
        "console.log(JSON.stringify({ leg: cas.leg.map(c => Ch.fitLegendRect(c[1], c[2], c[3], {x: c[4][0], y: c[4][1], w: c[4][2], h: c[4][3]}, c[5], c[6])),"
        " tit: cas.tit.map(c => Ch.titleBox(c[0], c[1], c[2], c[3], c[4])) }));\n", encoding="utf-8")
    titres = [("Titre du graphique", 13.75, False, 320, 216), ("Axe X", 11.55, True, 320, 216), ("Un titre beaucoup trop long pour tenir", 30, False, 120, 80)]
    (tmp_path / "cas.json").write_text(json.dumps({"leg": cas, "tit": titres}), encoding="utf-8")
    js = json.loads(subprocess.run([str(NODE), str(script), str(tmp_path / "cas.json")], capture_output=True, text=True, check=True).stdout)
    for c, j in zip(cas, js["leg"]):
        noms = [i["name"] for i in c[1]]
        py = EG.legende_ajustee(noms, [i["swatch"] == "line" for i in c[1]], c[2], c[3], *c[4], c[5], c[6])
        assert all(abs(a - b) < 1e-9 for a, b in zip(py, (j["x"], j["y"], j["w"], j["h"]))), (c[0], py, j)
        x, y, w, h = py
        assert 0 <= x and 0 <= y and x + w <= c[5] + 1e-9 and y + h <= c[6] + 1e-9, c[0]   # toujours dans le graphique
        assert w >= c[4][2] - 1e-9 and h >= min(c[4][3], c[6]) - 1e-9, c[0]                 # jamais plus petit que demandé
    for t, j in zip(titres, js["tit"]):
        assert all(abs(a - b) < 1e-9 for a, b in zip(EG.boite_titre(*t), (j["w"], j["h"]))), (t, j)


def _graphe_brut(s, nom, x, genre=XL_CHART_TYPE.COLUMN_CLUSTERED):
    d = CategoryChartData()
    d.categories = ["T1", "T2", "T3"]
    if genre in (XL_CHART_TYPE.PIE, XL_CHART_TYPE.DOUGHNUT):
        d.add_series("Poids", (50, 30, 20))
    else:
        d.add_series("Fonds A", (1, 2, 3))
        d.add_series("Fonds B", (2, 1, 3))
    g = s.shapes.add_chart(genre, Pt(x), Pt(20), Pt(300), Pt(200), d)
    g.name = nom
    return g.chart


def _sppr(parent, xml):
    """Remplace le spPr d'un nœud de graphique par le fragment DrawingML donné (fichier synthétique)."""
    for n in parent.findall("c:spPr", NS):
        parent.remove(n)
    sp = etree.fromstring(f'<c:spPr xmlns:c="{NS["c"]}" xmlns:a="{NS["a"]}">{xml}</c:spPr>')
    ancre = parent.find("c:chart", NS)
    if ancre is not None:
        ancre.addnext(sp)
    else:
        parent.append(sp)


def test_p10_d7_transparences_importees(tmp_path):
    """D7 : aplats sRVB, couleurs du thème (alpha, alphaMod, lumMod), absence de remplissage, 0 % / 100 %, dégradé signalé."""
    r = reglages(tmp_path)
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[6])
    cas = {
        "OPAQUE": ('<a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill>', '<a:noFill/>'),
        "TRANSP": ('<a:solidFill><a:srgbClr val="F2F4F7"><a:alpha val="35000"/></a:srgbClr></a:solidFill>',
                   '<a:solidFill><a:srgbClr val="DDEBF7"><a:alpha val="0"/></a:srgbClr></a:solidFill>'),
        "THEME": ('<a:solidFill><a:schemeClr val="accent1"><a:lumMod val="50000"/><a:alpha val="50000"/></a:schemeClr></a:solidFill>',
                  '<a:solidFill><a:schemeClr val="bg1"><a:alphaMod val="40000"/></a:schemeClr></a:solidFill>'),
        "AUCUN": ('<a:noFill/>', ''),
        "DEGRADE": ('<a:gradFill><a:gsLst><a:gs pos="0"><a:srgbClr val="FF0000"/></a:gs><a:gs pos="100000"><a:srgbClr val="0000FF"/></a:gs></a:gsLst></a:gradFill>',
                    '<a:solidFill><a:srgbClr val="123456"><a:alpha val="100000"/></a:srgbClr></a:solidFill>'),
    }
    for i, (nom, (fond, zone)) in enumerate(cas.items()):
        ch = _graphe_brut(s, nom, 10 + 150 * i)
        cs = ch._chartSpace
        _sppr(cs, fond)
        if zone:
            _sppr(cs.find("c:chart/c:plotArea", NS), zone)
    src = tmp_path / "transparences.pptx"
    prs.save(src)
    m, _ = conversion.convertir(r, src, None, src.name)
    e = par_nom(m)
    st = {n: e[n]["style"] for n in e}
    assert st["OPAQUE"]["background"] == "#FFFFFF" and "backgroundOpacity" not in st["OPAQUE"] and "plotArea" not in st["OPAQUE"]
    assert st["TRANSP"]["background"] == "#F2F4F7" and st["TRANSP"]["backgroundOpacity"] == 0.35
    assert st["TRANSP"]["plotArea"] == {"background": "#DDEBF7", "opacity": 0.0}            # 0 % ≠ aucun remplissage
    assert st["THEME"]["backgroundOpacity"] == 0.5 and st["THEME"]["background"] and st["THEME"]["background"] != "#FFFFFF"
    assert st["THEME"]["plotArea"]["opacity"] == 0.4 and st["THEME"]["plotArea"]["background"]
    assert not st["AUCUN"].get("background") and "plotArea" not in st["AUCUN"]
    assert not st["DEGRADE"].get("background") and "dégradé" in e["DEGRADE"]["description"]   # signalé, jamais approché
    assert st["DEGRADE"]["plotArea"] == {"background": "#123456"}                              # 100 % = opaque (clé absente)
    assert not projets.erreurs(m)


def _layout(parent, valeurs, avant="c:legendPos"):
    lay = parent.find("c:layout", NS)
    if lay is None:
        lay = etree.Element(f'{{{NS["c"]}}}layout')
        ancre = parent.find(avant, NS)
        (ancre.addnext(lay) if ancre is not None else parent.insert(0, lay))
    for n in list(lay):
        lay.remove(n)
    ml = etree.SubElement(lay, f'{{{NS["c"]}}}manualLayout')
    for k, v in valeurs:
        etree.SubElement(ml, f'{{{NS["c"]}}}{k}').set("val", str(v))


def test_p10_d8_positions_natives_importees(tmp_path):
    """D8 : positions PowerPoint (edge, zone intérieure) reprises ; modes factor / zone extérieure non convertibles :
    disposition automatique, signalée ; secteurs et anneaux ; w/h en mode edge (bord droit / bas)."""
    r = reglages(tmp_path)
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[6])
    natif = _graphe_brut(s, "NATIF", 10)
    natif.has_title = True
    natif.chart_title.text_frame.text = "Titre natif"
    natif.has_legend = True
    cs = natif._chartSpace
    _layout(cs.find("c:chart/c:plotArea", NS), [("layoutTarget", "inner"), ("xMode", "edge"), ("yMode", "edge"), ("x", 0.2), ("y", 0.25), ("w", 0.6), ("h", 0.5)])
    _layout(cs.find("c:chart/c:legend", NS), [("xMode", "edge"), ("yMode", "edge"), ("wMode", "edge"), ("hMode", "edge"), ("x", 0.1), ("y", 0.8), ("w", 0.9), ("h", 0.95)])
    _layout(cs.find("c:chart/c:title", NS), [("xMode", "edge"), ("yMode", "edge"), ("x", 0.4), ("y", 0.05)], avant="c:tx")
    facteur = _graphe_brut(s, "FACTEUR", 330)
    facteur.has_legend = True
    _layout(facteur._chartSpace.find("c:chart/c:plotArea", NS), [("x", 0.05), ("y", 0.05), ("w", 0.5), ("h", 0.5)])                      # factor (défaut)
    _layout(facteur._chartSpace.find("c:chart/c:legend", NS), [("xMode", "edge"), ("yMode", "factor"), ("x", 0.1), ("y", 0.1), ("w", 0.3), ("h", 0.1)])
    exterieur = _graphe_brut(s, "EXTERIEUR", 650)
    _layout(exterieur._chartSpace.find("c:chart/c:plotArea", NS), [("layoutTarget", "outer"), ("xMode", "edge"), ("yMode", "edge"), ("x", 0.1), ("y", 0.1), ("w", 0.8), ("h", 0.7)])
    for nom, genre, x in (("CAMEMBERT", XL_CHART_TYPE.PIE, 10), ("ANNEAU", XL_CHART_TYPE.DOUGHNUT, 330)):
        ch = _graphe_brut(s, nom, x, genre)
        ch._chartSpace.find("c:chart/c:plotArea", NS)
        _layout(ch._chartSpace.find("c:chart/c:plotArea", NS), [("layoutTarget", "inner"), ("xMode", "edge"), ("yMode", "edge"), ("x", 0.15), ("y", 0.1), ("w", 0.5), ("h", 0.7)])
    src = tmp_path / "positions.pptx"
    prs.save(src)
    m, _ = conversion.convertir(r, src, None, src.name)
    e = par_nom(m)
    lay = e["NATIF"]["style"]["layout"]
    assert lay["plot"] == {"x": 0.2, "y": 0.25, "w": 0.6, "h": 0.5}
    assert lay["legend"] == {"x": 0.1, "y": 0.8, "w": 0.8, "h": 0.15}          # wMode / hMode edge : bords convertis en tailles
    assert lay["title"] == {"x": 0.4, "y": 0.05}
    assert "layout" not in e["FACTEUR"]["style"] and "zone de traçage" in e["FACTEUR"]["description"] and "légende" in e["FACTEUR"]["description"]
    assert "layout" not in e["EXTERIEUR"]["style"] and "zone de traçage" in e["EXTERIEUR"]["description"]
    for nom in ("CAMEMBERT", "ANNEAU"):
        assert e[nom]["style"]["layout"] == {"plot": {"x": 0.15, "y": 0.1, "w": 0.5, "h": 0.7}}, nom
    assert not projets.erreurs(m)


def test_p10_d9c_demi_anneau_proprietes_en_sommeil(tmp_path):
    """D9-C (arbitrage « conserver en sommeil ») : un demi-anneau garde style.layout / style.plotArea (contrat valide),
    mais ni le rendu ni l'export natif P6-27 ne les appliquent ; l'anneau complet les retrouve."""
    r = reglages(tmp_path)
    src = tmp_path / "source.pptx"
    source(src)
    m, _ = conversion.convertir(r, src, None, src.name)
    cam = par_nom(m)["CAM"]
    cam["content"]["chartType"] = "doughnut"
    cam["style"]["pie"] = {"holeRatio": 0.5, "arc": "half", "startAngleDeg": 0, "sort": "none"}
    cam["style"]["layout"] = {"plot": {"x": 0.1, "y": 0.1, "w": 0.5, "h": 0.5}, "title": {"x": 0.5, "y": 0.5}}
    cam["style"]["plotArea"] = {"background": "#DDEBF7"}
    m["slides"][0]["elements"] = [cam]
    assert not projets.erreurs(m)
    z = zipfile.ZipFile(io.BytesIO(exporter(r, m)))
    xml = b"".join(z.read(n) for n in z.namelist() if n.startswith("ppt/charts/chart") and n.endswith(".xml"))
    assert b"DDEBF7" not in xml and b'<c:x val="0.1"/>' not in xml and b'<c:x val="0.5"/>' not in xml   # en sommeil : rien d'exporté


def test_p10_d9f_export_tous_types_pour_recette_powerpoint(tmp_path):
    """D9-F : colonnes, barres, courbes, aires, combiné, nuage, camembert, anneau (positions, fonds, opacités, contour,
    couleurs) et demi-anneau (propriétés en sommeil) exportés en graphiques natifs ; le PPTX sert à la recette
    PowerPoint réelle (TRAME_P10_PREUVES). Vérifie ici l'OOXML : natif, sans image ni ligne ajoutée."""
    r = reglages(tmp_path)
    src = tmp_path / "source.pptx"
    source(src)
    m, _ = conversion.convertir(r, src, None, src.name)
    els = par_nom(m)
    col = els["COL"]
    combo, nuage = copy.deepcopy(col), copy.deepcopy(col)
    combo["name"], nuage["name"] = "CMB", "NUA"
    for e in (combo, nuage):
        e["elementId"] = "el-" + e["name"].lower()
        e["bindings"] = [dict(b, bindingId=b["bindingId"] + e["name"]) for b in e["bindings"]]
        for s in e["content"]["series"]:
            s["bindingId"] += e["name"]
    combo["style"]["seriesStyles"]["s2"]["chartType"] = "line"
    nuage["content"].update(chartType="scatter", xKind="number")
    for s in nuage["content"]["series"]:
        s["cachedPoints"] = [{"x": i + 1.5, "y": p["y"]} for i, p in enumerate(s["cachedPoints"])]
    nuage["style"]["axisX"] = {"show": True, "title": None, "format": {"kind": "number", "decimals": 1, "currency": None}}
    ann = copy.deepcopy(els["CAM"])
    ann["name"], ann["elementId"] = "ANN", "el-ann"
    ann["bindings"] = [dict(b, bindingId=b["bindingId"] + "ANN") for b in ann["bindings"]]
    for p_ in ann["content"]["slices"]:
        p_["bindingId"] = p_["bindingId"] + "ANN" if p_["bindingId"] else None
    ann["content"]["chartType"] = "doughnut"
    ann["style"]["pie"] = {"holeRatio": 0.5}
    demi = copy.deepcopy(ann)
    demi["name"], demi["elementId"] = "DEMI", "el-demi"
    demi["bindings"] = [dict(b, bindingId=b["bindingId"] + "D") for b in demi["bindings"]]
    for p_ in demi["content"]["slices"]:
        p_["bindingId"] = p_["bindingId"] + "D" if p_["bindingId"] else None
    demi["style"]["pie"] = {"holeRatio": 0.5, "arc": "half", "startAngleDeg": 0, "sort": "none"}
    tous = [els[n] for n in ("COL", "LIG", "BAR", "AIR", "CAM")] + [combo, nuage, ann, demi]
    for i, e in enumerate(tous):
        e["layout"] = {"x": 0.01 + (i % 3) * 0.33, "y": 0.01 + (i // 3) * 0.33, "width": 0.31, "height": 0.31, "rotation": 0}
        personnaliser(e, dispo=e["content"]["chartType"] not in ("pie", "doughnut"))
        if e["content"]["chartType"] in ("pie", "doughnut"):
            e["style"]["layout"] = {"plot": {"x": 0.1, "y": 0.2, "w": 0.5, "h": 0.55}, "legend": {"x": 0.62, "y": 0.2, "w": 0.36, "h": 0.6}, "title": {"x": 0.05, "y": 0.03}}
            e["style"]["legendPosition"] = "right"
            e["style"]["sliceStyles"][e["content"]["slices"][1]["sliceKey"]]["color"] = "#00A86B"
        else:
            e["style"]["seriesStyles"]["s2"]["color"] = "#C00000"
    m["slides"][0]["elements"] = tous
    assert not projets.erreurs(m)
    contenu = exporter(r, m)
    preuves = os.environ.get("TRAME_P10_PREUVES")
    if preuves:
        (Path(preuves) / "pptx").mkdir(parents=True, exist_ok=True)
        (Path(preuves) / "pptx" / "P10_D9F_tous_types.pptx").write_bytes(contenu)
        (Path(preuves) / "pptx" / "P10_D9F_tous_types_modele.json").write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
    z = zipfile.ZipFile(io.BytesIO(contenu))
    assert not [n for n in z.namelist() if n.startswith("ppt/media/")]
    slide, graphes = graphes_xml(z)
    assert sorted(graphes) == sorted(e["name"] for e in tous) and not slide.findall(".//p:cxnSp", NS)
    assert b"DDEBF7" not in etree.tostring(graphes["DEMI"])   # demi-anneau : zone de traçage en sommeil
