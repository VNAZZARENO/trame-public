"""P10-11 (D1) — import PowerPoint : le TYPE D'AXE du fichier décide. c:dateAx → axe temporel proportionnel (timeScale « time »),
c:catAx → par observation, jamais déduit du texte des libellés ; limites, format, unités et système de dates (1900 / 1904) relus
dans le fichier. Parcours complet PowerPoint → TRAME → PowerPoint. Fichiers synthétiques python-pptx ; moteurs réels."""
import datetime as dt
import io
from pathlib import Path

from fastapi.testclient import TestClient
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches

from trame import conversion, projets
from trame_api import creer_app
from test_p10_d12_d13_export import reglages


def pptx(chemin, categories, retouche=None):
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    s = prs.slides.add_slide(prs.slide_layouts[6])
    d = CategoryChartData()
    d.categories = categories
    d.add_series("Série", [1.0 + i for i in range(len(categories))])
    gf = s.shapes.add_chart(XL_CHART_TYPE.LINE_MARKERS, Inches(1), Inches(1), Inches(8), Inches(4), d)
    gf.name = "Courbe"
    if retouche:
        retouche(gf.chart._chartSpace)
    prs.save(chemin)


def importer(tmp, categories, nom, retouche=None):
    r = reglages(tmp)
    src = tmp / f"{nom}.pptx"
    pptx(src, categories, retouche)
    m, _ = conversion.convertir(r, src, None, src.name)
    return r, m, next(e for s in m["slides"] for e in s["elements"] if e["kind"] == "chart")


def exporter(r, m):
    p = projets.creer(r, m, "Import axes")
    rep = TestClient(creer_app(r)).post(f"/api/projets/{p['projectId']}/export.pptx", json={"revision": p["trame"]["revision"], "confirmations": ["origine-indisponible"]})
    assert rep.status_code == 200, rep.text
    gf = next(sh for sh in Presentation(io.BytesIO(rep.content)).slides[0].shapes if sh.has_chart)
    return gf.chart._chartSpace


C = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"
IRREGULIER = [dt.date(2026, 1, 1), dt.date(2026, 1, 2), dt.date(2026, 1, 31), dt.date(2026, 6, 15)]


def serie_excel(d):
    return (d - dt.date(1899, 12, 30)).days


def ajouter(axe, tag, val, avant):
    """Insère c:<tag val> dans l'axe avant le premier élément de `avant` (ordre CT_DateAx)."""
    from lxml import etree
    n = etree.Element(C + tag)
    n.set("val", str(val))
    ref = next((e for e in axe if etree.QName(e).localname in avant), None)
    (ref.addprevious(n) if ref is not None else axe.append(n))


def test_dateax_irregulier_devient_temporel_proportionnel_et_revient_dateax(tmp_path):
    r, m, ch = importer(tmp_path, IRREGULIER, "dates")
    ax = ch["style"]["axisX"]
    assert ch["content"]["xKind"] == "date" and ax["timeScale"] == "time", ax
    assert [p["x"] for p in ch["content"]["series"][0]["cachedPoints"]] == [d.isoformat() for d in IRREGULIER]   # dates et valeurs d'origine
    assert [p["y"] for p in ch["content"]["series"][0]["cachedPoints"]] == [1.0, 2.0, 3.0, 4.0]
    xml = exporter(r, m)
    assert xml.xpath(".//c:dateAx") and not xml.xpath(".//c:catAx")                      # type d'axe d'origine conservé
    assert [int(float(v)) for v in xml.xpath(".//c:ser[1]/c:cat//c:v/text()")] == [serie_excel(d) for d in IRREGULIER]
    assert [float(v) for v in xml.xpath(".//c:ser[1]/c:val//c:v/text()")] == [1.0, 2.0, 3.0, 4.0]


def test_dateax_limites_format_et_intervalles_natifs_relus_puis_reexportes(tmp_path):
    def retouche(cs):
        ax = cs.xpath(".//c:dateAx")[0]
        sc = ax.find(C + "scaling")
        from lxml import etree
        for tag, d in (("max", dt.date(2026, 9, 30)), ("min", dt.date(2025, 12, 1))):
            e = etree.SubElement(sc, C + tag)
            e.set("val", str(serie_excel(d)))
        nf = ax.find(C + "numFmt")
        nf.set("formatCode", "mmmm yyyy"), nf.set("sourceLinked", "0")
        ajouter(ax, "majorUnit", 2, ("minorUnit", "extLst")), ajouter(ax, "majorTimeUnit", "months", ("minorUnit", "extLst"))
        ajouter(ax, "minorUnit", 15, ("extLst",)), ajouter(ax, "minorTimeUnit", "days", ("extLst",))
    r, m, ch = importer(tmp_path, IRREGULIER, "lim", retouche)
    ax = ch["style"]["axisX"]
    assert ax["min"] == "2025-12-01" and ax["max"] == "2026-09-30" and ax["labelFormat"] == "full", ax
    assert ax["ticks"] == {"majorStep": 2.0, "majorUnit": "months", "minorStep": 15.0, "minorUnit": "days"}, ax
    xml = exporter(r, m)
    a = xml.xpath(".//c:dateAx")[0]
    assert a.xpath("c:scaling/c:min/@val") == [str(serie_excel(dt.date(2025, 12, 1)))] and a.xpath("c:scaling/c:max/@val") == [str(serie_excel(dt.date(2026, 9, 30)))]
    assert a.xpath("c:numFmt/@formatCode") == ["mmmm yyyy"] and a.xpath("c:majorUnit/@val") == ["2"] and a.xpath("c:majorTimeUnit/@val") == ["months"]
    assert a.xpath("c:minorUnit/@val") == ["15"] and a.xpath("c:minorTimeUnit/@val") == ["days"]


def test_format_personnalise_non_representable_reste_absent_sans_inventer(tmp_path):
    def retouche(cs):
        nf = cs.xpath(".//c:dateAx/c:numFmt")[0]
        nf.set("formatCode", "dddd d mmm"), nf.set("sourceLinked", "0")
    _, _, ch = importer(tmp_path, IRREGULIER, "perso", retouche)
    ax = ch["style"]["axisX"]
    assert "labelFormat" not in ax and ax["timeScale"] == "time" and "min" not in ax and "ticks" not in ax, ax   # rien d'inventé


def test_axe_categoriel_de_dates_texte_reste_categoriel(tmp_path):
    cats = ["2026-01-28", "2026-02-28", "2026-03-28"]
    r, m, ch = importer(tmp_path, cats, "catdates")
    assert ch["content"]["xKind"] == "category" and "timeScale" not in ch["style"]["axisX"]
    xml = exporter(r, m)
    assert xml.xpath(".//c:catAx") and not xml.xpath(".//c:dateAx")
    assert xml.xpath(".//c:ser[1]/c:cat//c:v/text()") == cats                       # libellés intacts


def test_axe_categoriel_texte(tmp_path):
    cats = ["Allemagne", "France", "Espagne", "Italie"]
    r, m, ch = importer(tmp_path, cats, "cats")
    assert ch["content"]["xKind"] == "category" and not ({"timeScale", "labelFormat", "ticks", "min", "max"} & set(ch["style"]["axisX"]))
    xml = exporter(r, m)
    assert xml.xpath(".//c:catAx") and not xml.xpath(".//c:dateAx") and xml.xpath(".//c:ser[1]/c:cat//c:v/text()") == cats


def test_systeme_de_dates_1904(tmp_path):
    from lxml import etree
    def retouche(cs):
        d = cs.find(C + "date1904")
        if d is None:
            d = etree.Element(C + "date1904")
            cs.insert(0, d)
        d.set("val", "1")
        for v in cs.xpath(".//c:ser[1]/c:cat//c:pt/c:v"):   # séries relues en 1904 : même date réelle = série 1900 − 1462
            v.text = str(int(float(v.text)) - 1462)
    _, _, ch = importer(tmp_path, IRREGULIER, "d1904", retouche)
    assert [p["x"] for p in ch["content"]["series"][0]["cachedPoints"]] == [d.isoformat() for d in IRREGULIER]


def test_graphique_nuage_numerique_non_converti_en_axe_temporel(tmp_path):
    from pptx.chart.data import XyChartData
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[6])
    d = XyChartData()
    sr = d.add_series("XY")
    for x, y in ((1, 2), (5, 3), (10, 4)):
        sr.add_data_point(x, y)
    s.shapes.add_chart(XL_CHART_TYPE.XY_SCATTER, Inches(1), Inches(1), Inches(6), Inches(4), d)
    src = tmp_path / "xy.pptx"
    prs.save(src)
    m, _ = conversion.convertir(reglages(tmp_path), src, None, src.name)
    assert not any(e["kind"] == "chart" and e["content"].get("xKind") == "date" for sl in m["slides"] for e in sl["elements"])   # limite documentée : image
