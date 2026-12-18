"""Batch 10 — intégration P10-14 + P10-15 : propriétés d'apparence des thèmes graphiques (quadrillage, libellés d'axes, espacement des colonnes, taille des marqueurs)
réellement écrites dans le graphique PowerPoint NATIF (XML), coexistence avec marges, limites d'axes, dates, empilement, légende, axes secondaires, zone de tracé
inexploitable (10 scénarios combinés). Données synthétiques ; les propriétés sont portées directement par les graphiques (application des thèmes : P10-21, non développée)."""
import copy
import io
import json
import os
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from trame import projets
from trame_api import creer_app
from test_p10_01_composants_graphiques import par_nom, graphes_xml
from test_p10_06_d4_reimport import modele
from test_p10_10_marges_export import export_complet

PREUVES = os.environ.get("TRAME_P6_AUDIT_DIR")
NS = {"c": "http://schemas.openxmlformats.org/drawingml/2006/chart", "a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
LABELS_X = {"fontFamily": "Arial", "fontSizePt": 14, "color": "#AA0000", "bold": True}
LABELS_Y = {"fontFamily": "Verdana", "fontSizePt": 8, "color": "#0000CC"}
GRILLE = {"value": {"color": "#112233", "widthPt": 2, "dash": "dash", "intensity": "full"},
          "category": {"show": True, "color": "#445566", "widthPt": 1, "dash": "dot", "intensity": "light"}}
MARGES = {"mode": "custom", "top": 4, "right": 30, "bottom": 12, "left": 8}


def classeur(z):
    return sorted(json.dumps([c.value for c in row]) for n in z.namelist() if n.startswith("ppt/embeddings/") for row in load_workbook(io.BytesIO(z.read(n))).active.iter_rows())


def donnees(e):
    return json.dumps([e["content"], e["bindings"], e["layout"]], sort_keys=True)


def exporter_projet(tmp_path, mutateur, nom="B10"):
    r, m = modele(tmp_path)
    objets = par_nom(m)
    mutateur(objets)
    contenu, avert = export_complet(r, m, tmp_path, nom)
    z = zipfile.ZipFile(io.BytesIO(contenu))
    return z, graphes_xml(z)[1], avert, objets


def txpr(ax):
    d = ax.find("c:txPr/a:p/a:pPr/a:defRPr", NS)
    return {"sz": d.get("sz"), "b": d.get("b"), "typeface": d.find("a:latin", NS).get("typeface"), "couleur": d.find("a:solidFill/a:srgbClr", NS).get("val")}


def test_styles_de_theme_natifs_colonnes_axes_quadrillage_marqueurs(tmp_path):
    def appliquer(o):
        c, l = o["COL"], o["LIG"]
        c["style"].update(gapWidthPct=120, gridlines=copy.deepcopy(GRILLE), showGridlines=True)
        c["style"]["axisX"] = dict(c["style"]["axisX"], labelStyle=dict(LABELS_X))
        c["style"]["axisY"] = dict(c["style"]["axisY"], labelStyle=dict(LABELS_Y))
        for k in ("s1", "s2"):
            l["style"]["seriesStyles"][k].update(showMarkers=True, markerSizePt=9, lineWidthPt=2)
    z0, g0, _, _ = exporter_projet(tmp_path / "a", lambda o: None)
    z, g, avert, objets = exporter_projet(tmp_path / "b", appliquer)
    col, lig = g["COL"], g["LIG"]
    assert col.find(".//c:barChart/c:gapWidth", NS).get("val") == "120"                                  # espacement choisi
    assert g0["COL"].find(".//c:barChart/c:gapWidth", NS).get("val") == "39"                             # historique inchangé sans propriété
    cat, val = col.find(".//c:catAx", NS), col.find(".//c:valAx", NS)
    assert txpr(cat) == {"sz": "1400", "b": "1", "typeface": "Arial", "couleur": "AA0000"}               # axe X
    assert txpr(val)["sz"] == "800" and txpr(val)["typeface"] == "Verdana" and txpr(val)["couleur"] == "0000CC"   # axe Y, indépendant
    assert txpr(g0["COL"].find(".//c:catAx", NS))["sz"] != "1400"                                       # axe non stylé : rendu historique
    gv = val.find("c:majorGridlines/c:spPr/a:ln", NS)
    assert gv.get("w") == str(2 * 12700) and gv.find("a:solidFill/a:srgbClr", NS).get("val") == "112233" and gv.find("a:prstDash", NS).get("val") == "dash"
    gc = cat.find("c:majorGridlines/c:spPr/a:ln", NS)
    assert gc is not None and gc.find("a:solidFill/a:srgbClr", NS).get("val") == "445566" and gc.find("a:prstDash", NS).get("val") in ("sysDot", "dot")
    assert {m.get("val") for m in lig.iterfind(".//c:ser/c:marker/c:size", NS)} == {"9"}                 # taille indépendante du trait (2 pt)
    assert {m.get("val") for m in g0["LIG"].iterfind(".//c:ser/c:marker/c:size", NS)} != {"9"}
    assert not [n for n in z.namelist() if n.startswith("ppt/media/")] and classeur(z) == classeur(z0)    # natif, jamais rasterisé ; classeurs embarqués identiques
    if PREUVES:
        Path(PREUVES, "p10_b10_styles_natifs.pptx").write_bytes(zipbytes(z))


@pytest.mark.parametrize("gap", [0, 100, 300])
def test_gapwidth_trois_espacements(tmp_path, gap):
    z, g, _, _ = exporter_projet(tmp_path, lambda o: o["COL"]["style"].update(gapWidthPct=gap, chartMargins=copy.deepcopy(MARGES)))
    assert g["COL"].find(".//c:barChart/c:gapWidth", NS).get("val") == str(gap)                         # avec marges personnalisées
    assert g["COL"].find(".//c:plotArea/c:layout/c:manualLayout", NS) is not None                       # marges conservées
    if PREUVES:
        Path(PREUVES, f"p10_b10_gapwidth_{gap}.pptx").write_bytes(zipbytes(z))


def zipbytes(z):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as o:
        for i in z.infolist():
            o.writestr(i, z.read(i.filename))
    return b.getvalue()


def test_scenarios_combines_dix_cas(tmp_path):
    """Coexistence des moteurs des deux lignées dans un même export (marges P10-10 + échelles / quadrillage / axes P10-11..13 + thèmes P10-15)."""
    bilan = {}
    dates = ["2026-01-05", "2026-02-20", "2026-03-02", "2026-06-15"]

    def scenarios(o):
        l, c, b = o["LIG"], o["COL"], o["BAR"]
        # 1. courbe à dates irrégulières, limites X et marges asymétriques
        l["content"]["xKind"] = "date"
        for s in l["content"]["series"]:
            for p, d in zip(s["cachedPoints"], dates):
                p["x"] = d
        l["style"].update(axisX={"show": True, "title": None, "min": "2026-01-01", "max": "2026-07-01", "labelFormat": "monthYear", "timeScale": "time"}, chartMargins=copy.deepcopy(MARGES))
        # 2. colonnes, axe Y personnalisé et quadrillage
        c["style"].update(axisY={**c["style"]["axisY"], "min": 0, "max": 4, "labelStyle": dict(LABELS_Y)}, gridlines=copy.deepcopy(GRILLE), gapWidthPct=80)
        # 3. barres horizontales, marges et quadrillage par direction
        b["style"].update(chartMargins=copy.deepcopy(MARGES), gridlines=copy.deepcopy(GRILLE))

    z, g, avert, objets = exporter_projet(tmp_path / "s123", scenarios)
    ns = NS
    lig = g["LIG"]
    assert lig.find(".//c:dateAx", ns) is not None and lig.find(".//c:plotArea/c:layout/c:manualLayout", ns) is not None          # 1
    assert lig.find(".//c:dateAx/c:scaling/c:min", ns) is not None and lig.find(".//c:dateAx/c:scaling/c:max", ns) is not None
    col = g["COL"]
    assert float(col.find(".//c:valAx/c:scaling/c:min", ns).get("val")) == 0 and float(col.find(".//c:valAx/c:scaling/c:max", ns).get("val")) == 4   # 2
    assert col.find(".//c:valAx/c:majorGridlines/c:spPr/a:ln/a:prstDash", ns).get("val") == "dash" and col.find(".//c:barChart/c:gapWidth", ns).get("val") == "80"
    bar = g["BAR"]
    assert bar.find(".//c:barChart/c:barDir", ns).get("val") == "bar" and bar.find(".//c:plotArea/c:layout/c:manualLayout", ns) is not None    # 3
    assert bar.find(".//c:valAx/c:majorGridlines", ns) is not None and bar.find(".//c:catAx/c:majorGridlines", ns) is not None
    bilan["1-3"] = "ok"

    def scenarios2(o):
        c, l, a = o["COL"], o["LIG"], o["AIR"]
        # 4. empilé avec graduations et marges
        c["style"].update(stacking="stacked", chartMargins=copy.deepcopy(MARGES), axisY={**c["style"]["axisY"], "ticks": {"majorStep": 1}}, gridlines=copy.deepcopy(GRILLE))
        # 5. combiné avec marqueurs personnalisés
        l["style"]["seriesStyles"]["s2"].update(chartType="column")
        l["style"]["seriesStyles"]["s1"].update(showMarkers=True, markerSizePt=11)
        l["style"]["gapWidthPct"] = 60
        # 6. légende très longue et marges
        a["content"]["series"][0]["label"] = "Série à la désignation volontairement très longue pour la légende " * 2
        a["style"].update(chartMargins=copy.deepcopy(MARGES), showLegend=True, legendPosition="right")

    z2, g2, avert2, o2 = exporter_projet(tmp_path / "s456", scenarios2)
    col = g2["COL"]
    assert col.find(".//c:barChart/c:grouping", ns).get("val") == "stacked" and float(col.find(".//c:valAx/c:majorUnit", ns).get("val")) == 1     # 4
    assert col.find(".//c:plotArea/c:layout/c:manualLayout", ns) is not None
    lig = g2["LIG"]
    assert {m.get("val") for m in lig.iterfind(".//c:lineChart/c:ser/c:marker/c:size", ns)} >= {"11"}                                     # 5
    assert lig.find(".//c:barChart/c:gapWidth", ns).get("val") == "60"
    assert g2["AIR"].find(".//c:legend", ns) is not None                                                                                  # 6
    bilan["4-6"] = [(n, c) for n, c, _ in avert2]

    def scenarios3(o):
        c, l = o["COL"], o["LIG"]
        # 7. fenêtre temporelle et étiquette du dernier point
        l["content"]["xKind"] = "date"
        for s in l["content"]["series"]:
            for p, d in zip(s["cachedPoints"], dates):
                p["x"] = d
        l["style"].update(axisX={"show": True, "title": None, "min": "2026-02-01", "max": "2026-07-01", "timeScale": "time"}, dataLabels={"show": True, "lastPointOnly": True, "position": "auto", "content": "value"})
        # 8. historique à deux axes, données irrégulières
        c["content"]["series"][1]["cachedPoints"][1]["y"] = 1750.5
        c["style"]["seriesStyles"]["s2"].update(chartType="line", axis="secondary")
        c["style"]["axisY2"] = {"show": True, "title": None, "min": None, "max": None, "format": {"kind": "number", "decimals": 0, "currency": None}}

    z3, g3, avert3, o3 = exporter_projet(tmp_path / "s78", scenarios3)
    assert g3["LIG"].find(".//c:dateAx", ns) is not None and g3["LIG"].find(".//c:ser/c:dLbls", ns) is not None                         # 7
    assert len(g3["COL"].findall(".//c:valAx", ns)) == 2                                                                                  # 8 : deux axes de valeurs
    bilan["7-8"] = "ok"

    # 9. petit graphique : zone de tracé inexploitable = export refusé ; 10. graphique ordinaire équivalent = autorisé
    r, m = modele(tmp_path / "s910")
    o = par_nom(m)
    o["COL"]["layout"].update(width=0.08, height=0.06)
    o["COL"]["style"]["chartMargins"] = {"mode": "custom", "top": 60, "right": 60, "bottom": 60, "left": 60}
    p = projets.lire(r, projets.creer(r, m, "B10-9")["projectId"])
    client = TestClient(creer_app(r))
    corps = {"revision": p["trame"]["revision"], "confirmations": ["origine-indisponible"]}
    rap = client.post(f"/api/projets/{p['projectId']}/export/rapport", json=corps).json()
    assert rap["exportable"] is False and any(a["code"] == "zone-tracage-inexploitable" for a in rap["avertissements"])               # 9
    assert client.post(f"/api/projets/{p['projectId']}/export.pptx", json=corps).status_code != 200
    r2, m2 = modele(tmp_path / "s10")
    par_nom(m2)["COL"]["style"]["chartMargins"] = copy.deepcopy(MARGES)
    contenu, avert10 = export_complet(r2, m2, tmp_path / "s10", "B10-10")
    assert not any(c == "zone-tracage-inexploitable" for _, c, _ in avert10)                                                              # 10
    bilan["9-10"] = "ok"
    if PREUVES:
        Path(PREUVES, "p10_b10_scenarios_combines.json").write_text(json.dumps(bilan, ensure_ascii=False, indent=1), encoding="utf-8")
