"""P12-13 — aires natives démontrées, et refus explicite du reste. Données synthétiques."""
import copy
import io
import zipfile

from pptx import Presentation

from conftest import fixture_projet
from trame.export_graphiques import analyser_zones

NS = {"c": "http://schemas.openxmlformats.org/drawingml/2006/chart"}
DATES = ["2026-01-02", "2026-01-09", "2026-01-16"]


def _genre(_s):
    return "line"


def _axe(_s):
    return "primary"


def _zone(**extra):
    z = {"id": "z1", "mode": "between", "seriesA": "a", "seriesB": "b",
         "color": "#2366A8", "opacity": 40, "enabled": True}
    z.update(extra)
    return z


def _series(va, vb):
    series = [{"seriesKey": "a", "label": "A"}, {"seriesKey": "b", "label": "B"}]
    return series, [va, vb], DATES


def test_bande_positive_acceptee_croisement_lacune_zero_et_bas_auto_refuses():
    series, valeurs, cats = _series([4, 6, 5], [9, 12, 10])
    plans, causes = analyser_zones([_zone()], series, valeurs, cats, {}, None, _genre, _axe, False, False)
    assert causes == [] and plans[0]["parts"][1]["values"] == [5, 6, 5]
    assert analyser_zones([_zone(enabled=False)], series, valeurs, cats, {}, None, _genre, _axe, False, False) == ([], [])
    _, causes = analyser_zones([_zone()], series, [[4, 12, 5], [10, 6, 11]], cats, {}, None, _genre, _axe, False, False)
    assert any("croisent" in c for c in causes)
    _, causes = analyser_zones([_zone()], series, [[4, None, 5], [9, 12, 10]], cats, {}, None, _genre, _axe, False, False)
    assert any("manquante" in c for c in causes)
    _, causes = analyser_zones([_zone()], series, [[-4, -6, -5], [9, 12, 10]], cats, {}, None, _genre, _axe, False, False)
    assert any("zéro" in c for c in causes)
    _, causes = analyser_zones([_zone(mode="under", seriesB=None)], series, valeurs, cats, {}, None, _genre, _axe, False, False)
    assert any("automatique" in c for c in causes)
    plans, causes = analyser_zones(
        [_zone(mode="under")], series, [[7, 10, 8], [0, 0, 0]], cats, {"min": 2}, None, _genre, _axe, False, False)
    assert causes == [] and plans[0]["parts"][0]["values"] == [2, 2, 2]
    plans, causes = analyser_zones([_zone()], series, [[-9, -12, -10], [-4, -6, -5]], cats, {}, None, _genre, _axe, False, False)
    assert causes == [] and plans[0]["parts"][0]["values"] == [-4, -6, -5]
    series[0]["percentNature"] = "cumulative"
    series[1]["percentNature"] = "other"
    _, causes = analyser_zones([_zone()], series, valeurs, cats, {}, None, _genre, _axe, False, False)
    assert any("pourcentage" in c for c in causes)
    series[0]["synthetic"] = {"benchmark": "synthetique"}
    series[0]["percentNature"] = "other"
    _, causes = analyser_zones([_zone()], series, valeurs, cats, {}, None, _genre, _axe, False, False)
    assert any("pourcentage" in c for c in causes)
    series[1]["percentNature"] = "cumulative"
    _, causes = analyser_zones([_zone()], series, valeurs, cats, {}, None, _genre, _axe, False, False)
    assert causes == []
    series[1].pop("percentNature")
    _, causes = analyser_zones([_zone()], series, valeurs, cats, {}, None, _genre, _axe, False, False)
    assert causes == []


def _ligne(projet, ys):
    p = copy.deepcopy(projet)
    chart = next(e for s in p["slides"] for e in s["elements"] if e.get("kind") == "chart" and e["content"].get("chartType") == "line")
    series = chart["content"]["series"]
    if len(series) < 2:
        copie = copy.deepcopy(series[0])
        copie["seriesKey"] = "s-fill"
        copie["label"] = "Série remplissage"
        series.append(copie)
        chart["style"].setdefault("seriesStyles", {})["s-fill"] = {"chartType": "line", "color": "#A43F21"}
    for serie, y in zip(series, ys):
        serie["cachedPoints"] = [{"x": x, "y": v} for x, v in zip(DATES, y)]
    chart["content"]["series"] = series[:2]
    chart["style"]["showLegend"] = True
    chart["style"].pop("fillZones", None)
    return p, chart


def _exporter(client, enregistrer, projet):
    p = enregistrer(projet)
    return client.post(f"/api/projets/{p['projectId']}/export.pptx", json={"revision": p["trame"]["revision"]})


def _graphique(contenu, marque=None):
    prs = Presentation(io.BytesIO(contenu))
    for forme in (sh for sl in prs.slides for sh in sl.shapes if sh.has_chart):
        brut_xml = forme.chart._chartSpace.xml
        if isinstance(brut_xml, bytes):
            brut_xml = brut_xml.decode("utf-8")
        if marque is None or marque in brut_xml:
            return forme.chart
    raise AssertionError("graphique introuvable")


def test_export_bande_native_conserve_la_feuille_financiere_et_masque_les_auxiliaires(client, enregistrer):
    nu, chart = _ligne(fixture_projet(), ([4, 6, 5], [9, 12, 10]))
    avec = copy.deepcopy(nu)
    chart2 = next(e for s in avec["slides"] for e in s["elements"] if e.get("elementId") == chart["elementId"])
    chart2["style"]["showTitle"] = True
    chart2["style"]["title"] = "Titre conserve"
    chart2["style"]["fillZones"] = [_zone(seriesA=chart2["content"]["series"][0]["seriesKey"],
                                           seriesB=chart2["content"]["series"][1]["seriesKey"])]
    brut = _exporter(client, enregistrer, nu)
    plein = _exporter(client, enregistrer, avec)
    assert brut.status_code == 200 and plein.status_code == 200, plein.text
    g = _graphique(plein.content, "AUX")
    xml = g._chartSpace
    aires = xml.findall(".//c:areaChart", NS)
    assert len(aires) == 1 and aires[0].find("c:grouping", NS).get("val") == "stacked"
    assert [e.find("c:idx", NS).get("val") for e in xml.findall(".//c:legend/c:legendEntry", NS)] == ["0", "1"]
    assert xml.findtext(".//c:title/c:tx/c:strRef/c:f", namespaces=NS) == "Zones!$A$2"
    assert xml.findtext(".//c:title/c:tx/c:strRef/c:strCache/c:pt/c:v", namespaces=NS) == "Titre conserve"
    noms = [s.findtext("c:tx//c:v", namespaces=NS) for s in xml.findall(".//c:lineChart/c:ser", NS)]
    assert noms == [chart["content"]["series"][0].get("label") or chart["content"]["series"][0]["seriesKey"],
                    chart2["content"]["series"][1]["label"]]
    livre = g.part.chart_workbook.xlsx_part.blob
    with zipfile.ZipFile(io.BytesIO(livre)) as z:
        zone = next(z.read(n) for n in z.namelist() if n.startswith("xl/worksheets/sheet") and b"ZONE INVALIDE" in z.read(n))
        assert b"Titre conserve" in zone and b"ZONE INVALIDE" in zone
        assert any(n.startswith("xl/worksheets/sheet") and b"AUX" in z.read(n) for n in z.namelist())
        feuille = next(n for n in z.namelist() if n.startswith("xl/worksheets/sheet") and b"AUX" not in z.read(n))
        financier = z.read(feuille)
    with zipfile.ZipFile(io.BytesIO(_graphique(brut.content, chart2["content"]["series"][1]["label"]).part.chart_workbook.xlsx_part.blob)) as z:
        assert financier in [z.read(n) for n in z.namelist()]


def test_export_sans_titre_relie_quand_meme_le_diagnostic(client, enregistrer):
    projet, chart = _ligne(fixture_projet(), ([4, 6, 5], [9, 12, 10]))
    chart["style"]["showTitle"] = False
    chart["style"].pop("title", None)
    chart["style"]["fillZones"] = [_zone(seriesA=chart["content"]["series"][0]["seriesKey"],
                                          seriesB=chart["content"]["series"][1]["seriesKey"])]
    rep = _exporter(client, enregistrer, projet)
    assert rep.status_code == 200, rep.text
    xml = _graphique(rep.content, "AUX")._chartSpace
    assert xml.findtext(".//c:title/c:tx/c:strRef/c:f", namespaces=NS) == "Zones!$A$2"
    assert xml.findtext(".//c:title/c:tx/c:strRef/c:strCache/c:pt/c:v", namespaces=NS) in (None, "")


def test_export_pptx_refuse_une_zone_qui_croise_sans_la_retirer(client, enregistrer):
    projet, chart = _ligne(fixture_projet(), ([4, 12, 5], [10, 6, 11]))
    chart["style"]["fillZones"] = [_zone(seriesA=chart["content"]["series"][0]["seriesKey"],
                                          seriesB=chart["content"]["series"][1]["seriesKey"])]
    rep = _exporter(client, enregistrer, projet)
    assert rep.status_code == 422, rep.text
    assert "croisent" in rep.text and "Désactivez" in rep.text and chart["elementId"]
    chart["style"]["fillZones"][0]["enabled"] = False
    rep = _exporter(client, enregistrer, projet)
    assert rep.status_code == 200, rep.text
    xml = _graphique(rep.content, chart["content"]["series"][1].get("label") or chart["content"]["series"][1]["seriesKey"])._chartSpace
    assert xml.find(".//c:areaChart", NS) is None
