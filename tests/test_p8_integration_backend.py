"""Phase 8 — intégration générale, T-X12 : polices des graphiques à 2 / 2,5 / 3 pt (P8-10 C et D4, Batch 5) à l'import,
à l'export et au réimport, sans modifier les autres propriétés des graphiques. Données synthétiques, pas de LibreOffice.

Constats documentés (comportement antérieur à la Phase 8, aucun développement Phase 10) :
- l'export reprend les coefficients du rendu Workspace (chart-render.js) : axes 0,85 × et légende 0,9 × la police du
  graphique ; à 2 pt, les étiquettes d'axe sont donc écrites à 1,7 pt, comme à l'écran ;
- l'import ne reprend la taille des étiquettes de données que pour les camemberts et anneaux (conversion._camembert) ;
  pour un histogramme, la taille des étiquettes du fichier n'est pas reprise (dataLabels.fontSizePt absent) ;
- au réimport d'un export TRAME, les étiquettes « auto » d'un camembert reviennent avec leur rendu explicite
  (position insideEnd, couleur #FFFFFF) : constaté à l'identique sur la base Phase 7 ad0e883 à 4 pt."""
import io
import re
import zipfile

import pytest
from fastapi.testclient import TestClient
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Pt

from config import Settings
from trame import conversion, projets
from trame_api import creer_app


def reglages(tmp_path):
    r = Settings(data_dir=tmp_path / "data", dataloader_url="http://127.0.0.1:9/api", export_pptx=True)
    (r.data_dir / "images").mkdir(parents=True, exist_ok=True)
    return r


def source(path, t):
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[6])
    d = CategoryChartData()
    d.categories = ["T1", "T2", "T3"]
    d.add_series("Fonds", (1.5, 2.25, 3.5))
    d.add_series("Indice", (1.2, 2.0, 3.1))
    bar = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Pt(20), Pt(20), Pt(320), Pt(220), d).chart
    bar.font.size = Pt(t)
    bar.has_legend = True
    bar.plots[0].has_data_labels = True
    bar.plots[0].data_labels.font.size = Pt(t)
    p = CategoryChartData()
    p.categories = ["Actions", "Taux", "Crédit"]
    p.add_series("Poids", (0.5, 0.3, 0.2))
    pie = s.shapes.add_chart(XL_CHART_TYPE.PIE, Pt(380), Pt(20), Pt(300), Pt(220), p).chart
    pie.font.size = Pt(t)
    pie.plots[0].has_data_labels = True
    pie.plots[0].data_labels.font.size = Pt(t)
    prs.save(path)


def graphes(modele):
    return {e["content"]["chartType"]: e for e in modele["slides"][0]["elements"] if e["kind"] == "chart"}


def exporter(r, modele):
    p = projets.lire(r, projets.creer(r, modele, "T-X12 synthetique")["projectId"])
    rep = TestClient(creer_app(r)).post(f"/api/projets/{p['projectId']}/export.pptx",
                                        json={"revision": p["trame"]["revision"], "confirmations": ["origine-indisponible"]})
    assert rep.status_code == 200, rep.text
    return rep.content


@pytest.mark.parametrize("t", [2, 2.5, 3])
def test_tx12_polices_graphiques_import_export_reimport(tmp_path, t):
    r = reglages(tmp_path)
    src = tmp_path / "source.pptx"
    source(src, t)
    m, _ = conversion.convertir(r, src, None, src.name)
    g = graphes(m)
    assert set(g) == {"column", "pie"}
    assert g["column"]["style"]["fontSizePt"] == t and g["pie"]["style"]["fontSizePt"] == t
    assert g["pie"]["style"]["dataLabels"]["fontSizePt"] == t                      # étiquettes de données (camembert)
    contenu = exporter(r, m)
    z = zipfile.ZipFile(io.BytesIO(contenu))
    slide = z.read("ppt/slides/slide1.xml").decode("utf-8")
    assert "<p:pic>" not in slide and "<p:graphicFrame>" in slide                   # graphiques natifs, aucune image
    xmls = {n: z.read(n).decode("utf-8") for n in z.namelist() if re.match(r"ppt/charts/chart\d+\.xml$", n)}
    assert len(xmls) == 2
    pie = next(x for x in xmls.values() if "<c:pieChart>" in x)
    col = next(x for x in xmls.values() if "<c:barChart>" in x)
    assert set(re.findall(r'sz="(\d+)"', pie)) == {str(round(t * 100))}
    assert set(re.findall(r'<c:dLbls>.*?sz="(\d+)"', pie, re.S)) == {str(round(t * 100))}
    tailles = {int(x) for x in re.findall(r'sz="(\d+)"', col)}
    assert max(tailles) == round(t * 100) and min(tailles) == round(t * 85)          # police du graphique ; axes 0,85 ×
    out = tmp_path / "export.pptx"
    out.write_bytes(contenu)
    m2, _ = conversion.convertir(r, out, None, out.name)
    g2 = graphes(m2)
    for k in ("column", "pie"):
        assert g2[k]["style"]["fontSizePt"] == t
        assert g2[k]["content"]["chartType"] == g[k]["content"]["chartType"]
        assert [s.get("label") for s in g2[k]["content"]["series"]] == [s.get("label") for s in g[k]["content"]["series"]]
        for cle in ("showLegend", "legendPosition", "fontFamily", "showTitle"):
            assert g2[k]["style"].get(cle) == g[k]["style"].get(cle), (k, cle)
    dl, dl2 = g["pie"]["style"]["dataLabels"], g2["pie"]["style"]["dataLabels"]
    assert {k: v for k, v in dl2.items() if k not in ("position", "color")} == {k: v for k, v in dl.items() if k not in ("position", "color")}
    assert (dl["position"], dl["color"], dl2["position"], dl2["color"]) == ("auto", None, "insideEnd", "#FFFFFF")   # constat antérieur
    # P10-08 : l'ancien constat (taille des étiquettes d'un histogramme non importée) est corrigé : reprise à l'import et à l'aller-retour
    assert g["column"]["style"]["dataLabels"]["fontSizePt"] == t and g["column"]["style"]["dataLabels"]["show"] is True
    assert g2["column"]["style"]["dataLabels"]["fontSizePt"] == t
