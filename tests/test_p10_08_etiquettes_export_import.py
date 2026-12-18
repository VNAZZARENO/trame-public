"""P10-08 — étiquettes de données : export PowerPoint NATIF (c:dLbls / c:dLbl / c:dLblPos / c:showVal / c:showCatName / c:showPercent /
c:numFmt / c:txPr), données intactes (cache XML et classeur embarqué), aucune rasterisation ; réimport d'un fichier TRAME (aller-retour des
réglages représentables) et d'un fichier PowerPoint externe ; graphiques sans étiquettes inchangés. Données synthétiques."""
import io
import json
import os
import zipfile
from pathlib import Path

from openpyxl import load_workbook
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
from pptx.util import Pt

from trame import conversion
from test_p10_01_composants_graphiques import NS, par_nom, exporter, graphes_xml, reglages
from test_p10_06_d4_reimport import modele, reimporter

PREUVES = os.environ.get("TRAME_P6_AUDIT_DIR")
COL = {"show": True, "position": "center", "content": "value", "format": {"kind": "percent", "decimals": 2, "currency": None},
       "fontSizePt": 12, "color": "#AA3300", "lastPointOnly": False}
LIG = {"show": True, "position": "below", "content": "value", "format": {"kind": "currency", "decimals": 1, "currency": "EUR"},
       "fontSizePt": 10, "color": None, "lastPointOnly": True}
BAR = {"show": True, "position": "insideEnd", "content": "category", "format": None, "fontSizePt": None, "color": None, "lastPointOnly": False}
AIR = {"show": False, "position": "below", "content": "value", "format": {"kind": "bps", "decimals": 0, "currency": None},
       "fontSizePt": 20, "color": "#123456", "lastPointOnly": False}
CAM = {"show": True, "position": "outsideEnd", "content": "categoryPercent", "format": None, "fontSizePt": 11, "color": "#101828", "lastPointOnly": False}


def preparer(tmp_path):
    r, m = modele(tmp_path)
    els = par_nom(m)
    for nom, dl in (("COL", COL), ("LIG", LIG), ("BAR", BAR), ("AIR", AIR), ("CAM", CAM)):
        els[nom]["style"]["dataLabels"] = dict(dl)
    els["COL"]["style"]["seriesStyles"]["s2"]["dataLabels"] = {"show": False}
    els["BAR"]["style"]["seriesStyles"]["s2"]["dataLabels"] = {"position": "center"}
    return r, m, els


def dlbls(g):
    return [ser.find("c:dLbls", NS) for ser in g.iter("{%s}ser" % NS["c"])]


def val(n, tag):
    x = n.find(f"c:{tag}", NS)
    return None if x is None else x.get("val")


def caches(g):
    return [[float(v) for v in ser.xpath("c:val/c:numRef/c:numCache/c:pt/c:v/text()", namespaces=NS)] for ser in g.iter("{%s}ser" % NS["c"])]


def test_export_natif_reglages_donnees_intactes(tmp_path):
    r, m, els = preparer(tmp_path)
    contenu = exporter(r, m)
    z = zipfile.ZipFile(io.BytesIO(contenu))
    _, g = graphes_xml(z)
    assert not [n for n in z.namelist() if n.startswith("ppt/media/")]                                  # aucune rasterisation
    if PREUVES:
        Path(PREUVES, "p10_08_etiquettes.pptx").write_bytes(contenu)
    # colonnes : au centre, % en points (littéral, jamais x100), 12 pt, couleur ; 2e série masquée
    d1, d2 = dlbls(g["COL"])
    assert d2 is None and val(d1, "dLblPos") == "ctr" and val(d1, "showVal") == "1" and val(d1, "showCatName") == "0"
    code = d1.find("c:numFmt", NS).get("formatCode")
    assert code.startswith("#,##0.00") and '%"' in code and d1.find("c:numFmt", NS).get("sourceLinked") == "0"
    rpr = d1.find("c:txPr/a:p/a:pPr/a:defRPr", NS)
    assert rpr.get("sz") == "1200" and rpr.find("a:solidFill/a:srgbClr", NS).get("val") == "AA3300"
    # courbe : en dessous, devise, dernier point seul = c:dLbl supprimés sur les autres index
    for d in dlbls(g["LIG"]):
        assert val(d, "dLblPos") == "b" and "€" in d.find("c:numFmt", NS).get("formatCode")
        assert sorted(int(x.find("c:idx", NS).get("val")) for x in d.findall("c:dLbl", NS) if val(x, "delete") == "1") == [0, 1, 2]
    # barres : catégorie, à l'intérieur ; surcharge de position de la 2e série
    b1, b2 = dlbls(g["BAR"])
    assert val(b1, "showCatName") == "1" and val(b1, "showVal") == "0" and val(b1, "dLblPos") == "inEnd" and val(b2, "dLblPos") == "ctr"
    # aires : étiquettes masquées = aucune étiquette native
    assert all(d is None or val(d, "showVal") != "1" for d in dlbls(g["AIR"]))
    # camembert : nom et pourcentage de contribution, à l'extérieur
    (c,) = dlbls(g["CAM"])
    assert val(c, "showPercent") == "1" and val(c, "showCatName") == "1" and val(c, "dLblPos") == "outEnd"
    # données : cache XML et classeur embarqué = valeurs du modèle
    for nom in ("COL", "LIG", "BAR", "AIR"):
        assert caches(g[nom]) == [[p["y"] for p in s["cachedPoints"]] for s in els[nom]["content"]["series"]], nom
    assert caches(g["CAM"]) == [[s["value"] for s in els["CAM"]["content"]["slices"]]]
    wbs = [load_workbook(io.BytesIO(z.read(n))) for n in z.namelist() if n.startswith("ppt/embeddings/")]
    lignes = {tuple(c.value for c in row) for wb in wbs for row in wb.active.iter_rows()}
    assert ("T1", 1.5, 1.0) in lignes and ("T4", 2.0, 3.0) in lignes and ("Actions", 50, ) in {l[:2] for l in lignes}


def test_reimport_aller_retour_reglages_et_valeurs(tmp_path):
    r, m, els = preparer(tmp_path)
    retour = par_nom(reimporter(r, exporter(r, m), tmp_path))
    st = {n: retour[n]["style"] for n in retour}
    assert st["COL"]["dataLabels"] == COL and st["COL"]["seriesStyles"]["s2"]["dataLabels"] == {"show": False}
    assert st["LIG"]["dataLabels"]["position"] == "below" and st["LIG"]["dataLabels"]["lastPointOnly"] is True
    assert st["LIG"]["dataLabels"]["format"] == LIG["format"] and st["LIG"]["dataLabels"]["fontSizePt"] == 10
    assert st["LIG"]["dataLabels"]["color"] is None and "dataLabels" not in st["LIG"]["seriesStyles"]["s2"]   # « couleur de la série » retrouvée
    # D2 : réglage général = valeurs communes ; positions différentes portées par chaque série (valeurs EFFECTIVES identiques)
    from trame import export_graphiques as eg
    assert st["BAR"]["dataLabels"]["content"] == "category"
    assert [eg.etiquettes(st["BAR"], k)["position"] for k in ("s1", "s2")] == ["insideEnd", "center"]
    assert "dataLabels" not in st["AIR"]                                                               # masquées : non représentables (limite)
    assert st["CAM"]["dataLabels"]["content"] == "categoryPercent" and st["CAM"]["dataLabels"]["position"] == "outsideEnd"
    for nom in ("COL", "LIG", "BAR", "AIR"):
        assert [[p["y"] for p in s["cachedPoints"]] for s in retour[nom]["content"]["series"]] == \
               [[p["y"] for p in s["cachedPoints"]] for s in els[nom]["content"]["series"]], nom
        assert [s["label"] for s in retour[nom]["content"]["series"]] == [s["label"] for s in els[nom]["content"]["series"]]
    assert [s["value"] for s in retour["CAM"]["content"]["slices"]] == [50, 30, 20]
    if PREUVES:
        Path(PREUVES, "p10_08_reimport_trame.json").write_text(json.dumps({n: {"dataLabels": st[n].get("dataLabels"),
            "parSerie": {k: v.get("dataLabels") for k, v in (st[n].get("seriesStyles") or {}).items() if v.get("dataLabels")}} for n in st},
            ensure_ascii=False, indent=1), encoding="utf-8")


def externe(path):
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[6])
    d = CategoryChartData()
    d.categories = ["T1", "T2", "T3"]
    d.add_series("Fonds A", (1.25, -2.5, 0))
    d.add_series("Fonds B", (3.5, 4.0, 5.75))
    g = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Pt(20), Pt(20), Pt(320), Pt(220), d)
    g.name = "AVEC"
    pl = g.chart.plots[0]
    pl.has_data_labels = True
    dl = pl.data_labels
    dl.number_format, dl.number_format_is_linked = "0.0", False
    dl.position = XL_LABEL_POSITION.OUTSIDE_END
    dl.font.size = Pt(9)
    dl.font.color.rgb = RGBColor(0x22, 0x33, 0x44)
    dl.show_value = True
    g2 = s.shapes.add_chart(XL_CHART_TYPE.LINE, Pt(360), Pt(20), Pt(320), Pt(220), d)
    g2.name = "POURCENT"
    pl2 = g2.chart.plots[0]
    pl2.has_data_labels = True
    pl2.data_labels.number_format, pl2.data_labels.number_format_is_linked = "0%", False
    pl2.data_labels.show_value = True
    g3 = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Pt(20), Pt(260), Pt(320), Pt(220), d)
    g3.name = "SANS"
    prs.save(path)


def test_import_powerpoint_externe_et_graphique_sans_etiquettes(tmp_path):
    r = reglages(tmp_path)
    f = tmp_path / "externe.pptx"
    externe(f)
    m, _ = conversion.convertir(r, f, None, f.name)
    els = par_nom(m)
    dl = els["AVEC"]["style"]["dataLabels"]
    assert dl == {"show": True, "position": "outsideEnd", "content": "value", "format": {"kind": "number", "decimals": 1, "currency": None},
                  "fontSizePt": 9.0, "color": "#223344", "lastPointOnly": False}, dl
    assert [[p["y"] for p in s["cachedPoints"]] for s in els["AVEC"]["content"]["series"]] == [[1.25, -2.5, 0], [3.5, 4.0, 5.75]]
    # vrai format % Excel sur des valeurs qui ne sont pas des pourcentages : format ignoré (jamais x100), écart signalé
    p = els["POURCENT"]
    assert p["style"]["dataLabels"]["show"] is True and p["style"]["dataLabels"]["format"] is None
    assert "format % des étiquettes non repris" in p["description"]
    assert [[q["y"] for q in s["cachedPoints"]] for s in p["content"]["series"]] == [[1.25, -2.5, 0], [3.5, 4.0, 5.75]]
    assert "dataLabels" not in els["SANS"]["style"]                                                   # rétrocompatibilité : rien d'ajouté
    assert all("dataLabels" not in (v or {}) for v in els["SANS"]["style"]["seriesStyles"].values())
