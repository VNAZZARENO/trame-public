"""P12-26A — le PPTX identifie le graphique, ses dates, ses valeurs et le type d'axe des deux échelles."""
import io

from lxml import etree
from pptx import Presentation

from test_p10_11_d3_d5_export import export_complet, graphe

NS = {"c": "http://schemas.openxmlformats.org/drawingml/2006/chart"}
PTS = [("2026-01-02", 10.0), ("2026-01-05", 12.0), ("2026-01-06", 11.0)]
NOM = "Histogramme P12-26A"


def _valeurs(xml):
    ser = xml.find(".//c:ser", NS)
    return [float(v.text) for v in ser.findall("c:val//c:pt/c:v", NS)]


def _axe(xml):
    plot = xml.find("c:chart/c:plotArea", NS)
    return "date" if plot.find("c:dateAx", NS) is not None else "cat" if plot.find("c:catAx", NS) is not None else "?"


def test_histogramme_index_puis_temps(tmp_path):
    for echelle, axe in (("index", "cat"), ("time", "date")):
        r, m, ch = graphe(tmp_path / echelle, [PTS], {"timeScale": echelle}, "column", nom=NOM)
        ch["name"] = NOM
        ch["style"]["title"] = NOM
        ch["style"]["showTitle"] = True
        assert [(p["x"], p["y"]) for p in ch["content"]["series"][0]["cachedPoints"]] == PTS
        xml, _blob = export_complet(r, m)
        assert NOM in etree.tostring(xml, encoding=str)
        assert xml.find("c:chart/c:plotArea/c:barChart/c:barDir", NS).get("val") == "col"
        assert _valeurs(xml) == [10.0, 12.0, 11.0]
        assert _axe(xml) == axe, (echelle, etree.tostring(xml.find("c:chart/c:plotArea", NS))[:200])
        brut = etree.tostring(xml)
        assert b"c:dateAx" in brut if axe == "date" else b"c:dateAx" not in brut
