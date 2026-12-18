"""Base 100 (style.rebase) — export PowerPoint (classeur intégré, cache, formats), validation du contrat (poc2) et de l'API agent
(ElementStyle). Affichage seul : le modèle TRAME garde ses valeurs brutes. Oracle indépendant : valeurs recalculées ici."""
import copy
import io
import json
import re
import zipfile

import pytest
from fastapi.testclient import TestClient
from lxml import etree
from pptx import Presentation

from test_p10_11_import_echelle import importer, IRREGULIER
from trame import poc2, projets
from trame_api import creer_app
from trame.export_graphiques import base100

VL = [("2026-01-31", 250.0), ("2026-02-28", 275.0), ("2026-03-31", 225.0), ("2026-04-30", 300.0)]
IDX = [("2026-01-31", 4000.0), ("2026-02-28", 4400.0), ("2026-03-31", 3600.0), ("2026-04-30", 5000.0)]
PCT = {"kind": "percent", "decimals": 1, "currency": None}


def graphe(tmp, points_par_serie, axe=None, genre="line", nom="g"):
    """Graphique importé (fichier synthétique) puis séries remplacées : comme test_p10_11_d3_d5_export.graphe, sans openpyxl."""
    r, m, ch = importer(tmp, IRREGULIER, nom)
    base, series, liaisons = ch["content"]["series"][0], [], []
    for i, pts in enumerate(points_par_serie, start=1):
        s = copy.deepcopy(base)
        s["seriesKey"], s["label"], s["bindingId"] = f"s{i}", f"Série {i}", projets.nouvel_id("bnd")
        liaisons.append({"bindingId": s["bindingId"], "role": "series", "label": f"Série {i}", "seriesId": None, "universeId": None})
        s["cachedPoints"] = [{"x": x, "y": y} for x, y in pts]
        series.append(s)
    ch["bindings"] = liaisons
    ch["content"]["series"], ch["content"]["chartType"], ch["content"]["xKind"] = series, genre, "date"
    ch["style"]["seriesStyles"] = {s["seriesKey"]: {"color": "#1F77B4", "lineWidthPt": 2, "showMarkers": True} for s in series}
    ch["style"]["axisX"] = {"show": True, "title": None, "format": {"kind": "date", "decimals": 1, "currency": None}, **(axe or {})}
    return r, m, ch


def cache(xml, rang_serie, bloc):
    ser = xml.xpath(".//c:ser")[rang_serie]
    sortie = [None] * int(ser.xpath(f"c:{bloc}//c:ptCount/@val")[0])
    for pt in ser.xpath(f"c:{bloc}//c:pt"):
        sortie[int(pt.get("idx"))] = pt.xpath("c:v/text()")[0]
    return sortie


def colonne_classeur(blob, lettre):
    """Valeurs numériques d'une colonne de la première feuille du classeur intégré (lignes 2 et suivantes), lues dans le XML."""
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        feuille = etree.fromstring(z.read("xl/worksheets/sheet1.xml"))
    m = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    vals = []
    for c in feuille.xpath(f"//m:c[starts-with(@r, '{lettre}')]", namespaces=m):
        ligne = int(re.sub(r"\D", "", c.get("r")))
        if ligne > 1 and re.fullmatch(lettre + r"\d+", c.get("r")):
            v = c.xpath("m:v/text()", namespaces=m)
            vals.append(float(v[0]) if v else None)
    return vals


def export_complet(r, m):
    p = projets.creer(r, m, "B100")
    rep = TestClient(creer_app(r)).post(f"/api/projets/{p['projectId']}/export.pptx", json={"revision": p["trame"]["revision"], "confirmations": ["origine-indisponible"]})
    assert rep.status_code == 200, rep.text
    gf = next(sh for sh in Presentation(io.BytesIO(rep.content)).slides[0].shapes if sh.has_chart)
    return gf.chart._chartSpace, gf.chart.part.chart_workbook.xlsx_part.blob


def rebase(pts, base):
    return [round(100 * y / base, 9) for _, y in pts]


def test_courbes_rebasees_dans_le_classeur_et_le_cache_format_nombre(tmp_path):
    r, m, ch = graphe(tmp_path, [VL, IDX], {"timeScale": "index", "labelFormat": "monthYear"}, "line", nom="b100")
    ch["style"]["axisY"] = {"show": True, "title": None, "min": None, "max": None, "format": PCT}
    ch["style"]["dataLabels"] = {"show": True, "format": {"kind": "currency", "decimals": 0, "currency": "EUR"}}
    ch["style"]["rebase"] = True
    avant = json.dumps(ch["content"], sort_keys=True)
    xml, blob = export_complet(r, m)
    assert [float(v) for v in cache(xml, 0, "val")] == rebase(VL, 250.0) == [100.0, 110.0, 90.0, 120.0]
    assert [float(v) for v in cache(xml, 1, "val")] == rebase(IDX, 4000.0) == [100.0, 110.0, 90.0, 125.0]
    assert colonne_classeur(blob, "B") == [100.0, 110.0, 90.0, 120.0] and colonne_classeur(blob, "C") == [100.0, 110.0, 90.0, 125.0]
    axe = xml.xpath(".//c:valAx/c:numFmt/@formatCode")[0]
    etiquettes = xml.xpath(".//c:dLbls/c:numFmt/@formatCode")
    assert "%" not in axe and "€" not in axe and axe.endswith("0.0"), axe            # nombre, décimale de l'axe gardée
    assert etiquettes and all("%" not in f and "€" not in f for f in etiquettes), etiquettes
    assert json.dumps(ch["content"], sort_keys=True) == avant                       # modèle intact (valeurs brutes)


def test_sans_option_valeurs_brutes(tmp_path):
    r, m, ch = graphe(tmp_path, [VL], {"timeScale": "index", "labelFormat": "monthYear"}, "line", nom="brut")
    xml, blob = export_complet(r, m)
    assert [float(v) for v in cache(xml, 0, "val")] == [y for _, y in VL] and colonne_classeur(blob, "B") == [y for _, y in VL]


def test_fenetre_de_dates_base_au_premier_point_visible():
    contenu = {"chartType": "line", "xKind": "date", "series": [{"seriesKey": "s1", "cachedPoints": [{"x": x, "y": y} for x, y in VL]}]}
    c, st = base100(contenu, {"rebase": True, "axisX": {"min": "2026-02-01"}})
    assert [p["y"] for p in c["series"][0]["cachedPoints"]] == rebase(VL, 275.0)
    c, _ = base100(contenu, {"rebase": True})
    assert [p["y"] for p in c["series"][0]["cachedPoints"]] == rebase(VL, 250.0)
    assert contenu["series"][0]["cachedPoints"][0]["y"] == 250.0                     # copie : modèle intact
    zero = {"chartType": "line", "xKind": "category", "series": [{"seriesKey": "s1", "cachedPoints": [{"x": "a", "y": 0}, {"x": "b", "y": None}, {"x": "c", "y": 4}, {"x": "d", "y": 2}]}]}
    c, _ = base100(zero, {"rebase": True})
    assert [p["y"] for p in c["series"][0]["cachedPoints"]] == [0.0, None, 100.0, 50.0]


def test_combine_empile_et_types_sans_effet():
    pts = [{"x": x, "y": y} for x, y in VL]
    combine = {"chartType": "column", "xKind": "date", "series": [{"seriesKey": "s1", "cachedPoints": pts}, {"seriesKey": "s2", "cachedPoints": pts}]}
    st = {"rebase": True, "seriesStyles": {"s2": {"chartType": "line", "axis": "secondary"}}, "axisY": {"format": PCT}, "axisY2": {"show": True, "format": PCT}}
    c, nst = base100(combine, st)
    assert [p["y"] for p in c["series"][0]["cachedPoints"]] == [y for _, y in VL] and [p["y"] for p in c["series"][1]["cachedPoints"]] == rebase(VL, 250.0)
    assert nst["axisY"]["format"]["kind"] == "percent" and nst["axisY2"]["format"] == {"kind": "number", "decimals": 1, "currency": None}
    for genre, extra in (("area", {"stacking": "stacked"}), ("bar", {}), ("scatter", {})):
        contenu = {"chartType": genre, "xKind": "date", "series": [{"seriesKey": "s1", "cachedPoints": pts}]}
        assert base100(contenu, {"rebase": True, **extra})[0] is contenu, genre
    aires = {"chartType": "area", "xKind": "date", "series": [{"seriesKey": "s1", "cachedPoints": pts}]}
    assert base100(aires, {"rebase": True})[0] is not aires


@pytest.mark.parametrize("valeur, valide", [(True, True), (False, True), (None, True), ("oui", False), (1, False)])
def test_contrat_rebase_booleen(valeur, valide):
    contenu = {"chartType": "line", "xKind": "date", "series": []}
    erreurs = []
    poc2._controler_graphe(contenu, {"rebase": valeur}, erreurs.append)
    assert (not any("rebase" in e for e in erreurs)) == valide, erreurs


