"""P10-12 (D1, D2, D4) — réimport PowerPoint : conventions de pourcentage (opérateur % actif d'Excel ≠ « % » littéral de TRAME), graphiques
historiques à deux axes (toutes les séries, affectations, format propre à chaque axe), devises, points de base et visibilité de l'axe Y.
Fichiers réels du précédent ZIP (fixtures/p10_12) et fichiers synthétiques ; moteurs d'import / d'export réels ; oracle : XML + classeur."""
import copy
import io
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from lxml import etree
from openpyxl import load_workbook
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches

from test_p10_11_d3_d5_export import graphe, cache
from trame import conversion, projets
from trame_api import creer_app

FIX = Path(__file__).parent / "fixtures" / "p10_12"
C = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"
PTS = [("2026-01-01", 0.125), ("2026-02-01", 12.5), ("2026-03-01", -3.0), ("2026-04-01", 0.0), ("2026-05-01", 4.0)]


def importer_fichier(r, chemin):
    m, _ = conversion.convertir(r, chemin, None, Path(chemin).name)
    return m, [e for s in m["slides"] for e in s["elements"] if e["kind"] == "chart"]


def exporter(r, m, tmp_path, nom):
    p = projets.creer(r, m, nom)                                                                  # le modèle (réimporté) respecte le contrat
    rep = TestClient(creer_app(r)).post(f"/api/projets/{p['projectId']}/export.pptx", json={"revision": p["trame"]["revision"], "confirmations": ["origine-indisponible"]})
    assert rep.status_code == 200, rep.text
    f = tmp_path / f"{nom}.pptx"
    f.write_bytes(rep.content)
    return f


def ys(ch, k=0):
    return [p["y"] for p in ch["content"]["series"][k]["cachedPoints"]]


def reglages(tmp_path):
    from test_p10_11_import_echelle import reglages as R
    return R(tmp_path)


def retoucher(chemin, fn, sortie):
    """Modifie le XML du graphique (simulation d'un fichier EXTERNE, jamais d'un fichier issu de la recette Office)."""
    prs = Presentation(chemin)
    gf = next(sh for sh in prs.slides[0].shapes if sh.has_chart)
    fn(gf.chart._chartSpace)
    prs.save(sortie)
    return sortie


# ------------------------------------------------------------------------------------------------------------------- D1
def test_d1_pourcentage_litteral_trame_reimporte_sans_multiplication(tmp_path):
    r = reglages(tmp_path)
    _, (ch,) = importer_fichier(r, FIX / "Y8_format_pourcentage.pptx")
    assert ys(ch) == [0.125, 12.5, -3.0, 0.0, 4.0], ys(ch)                                       # jamais 12,5 / 1250 / -300 / 400
    ay = ch["style"]["axisY"]
    assert ay["format"]["kind"] == "percent" and ay["format"]["decimals"] == 1 and (ay["min"], ay["max"]) == (-5.0, 15.0)


def _pptx_externe(tmp_path, code, valeurs, minimum=None, maximum=None, majeur=None, mineur=None, nom="ext"):
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[6])
    d = CategoryChartData()
    d.categories = ["A", "B", "C", "D", "E"][:len(valeurs)]
    d.add_series("Rendement", valeurs)
    gf = s.shapes.add_chart(XL_CHART_TYPE.LINE_MARKERS, Inches(1), Inches(1), Inches(6), Inches(4), d)
    va = gf.chart.value_axis
    va.tick_labels.number_format, va.tick_labels.number_format_is_linked = code, False
    if minimum is not None:
        va.minimum_scale = minimum
    if maximum is not None:
        va.maximum_scale = maximum
    if majeur is not None:
        va.major_unit = majeur
    if mineur is not None:
        va.minor_unit = mineur
        from pptx.enum.chart import XL_TICK_MARK
        va.minor_tick_mark = XL_TICK_MARK.OUTSIDE
    f = tmp_path / f"{nom}.pptx"
    prs.save(f)
    return f


def test_d1_veritable_pourcentage_excel_normalise_bornes_et_graduations(tmp_path):
    r = reglages(tmp_path)
    f = _pptx_externe(tmp_path, "0.0%", (0.125, 0.5, -0.03, 0.0, None), minimum=-0.1, maximum=0.6, majeur=0.1, mineur=0.05, nom="vrai")
    _, (ch,) = importer_fichier(r, f)
    assert ys(ch) == [12.5, 50.0, -3.0, 0.0], ys(ch)                                            # ×100 (décimal exact) ; valeur manquante absente, jamais inventée
    ay = ch["style"]["axisY"]
    assert ay["format"]["kind"] == "percent" and (ay["min"], ay["max"]) == (-10.0, 60.0)
    assert ay["ticks"] == {"majorStep": 10.0, "minorMode": "custom", "minorStep": 5.0}, ay["ticks"]


@pytest.mark.parametrize("code,facteur", [("0.0\\%", 1), ('0.0" %"', 1), ("0.0", 1), ("0.0%", 100), ("0.0%;(0.0%)", 100), ("0.0%;-0.0", 1)])
def test_d1_conventions_de_format(tmp_path, code, facteur):
    r = reglages(tmp_path)
    f = _pptx_externe(tmp_path, code, (12.5, -3.0, 0.0), nom="c")
    _, (ch,) = importer_fichier(r, f)
    attendu = [12.5 * facteur, -3.0 * facteur, 0.0]
    assert ys(ch) == attendu, (code, ys(ch))
    if code == "0.0%;-0.0":
        assert "ambigu" in ch["description"]                                                      # aucune conversion arbitraire, diagnostic


def test_d1_aller_retour_repete_sans_multiplication_cumulative(tmp_path):
    r = reglages(tmp_path)
    for i, source in enumerate([FIX / "Y8_format_pourcentage.pptx", _pptx_externe(tmp_path, "0.0%", (0.125, -0.03, 0.0), nom="vrai2")]):
        m, (ch,) = importer_fichier(r, source)
        premier = ys(ch)
        for tour in range(3):                                                                     # export → réimport, trois fois
            m, (ch,) = importer_fichier(r, exporter(r, m, tmp_path, f"ar{i}_{tour}"))
            assert ys(ch) == premier, (i, tour, ys(ch), premier)
            assert ch["style"]["axisY"]["format"]["kind"] == "percent"


# ------------------------------------------------------------------------------------------------------------------- D2
def test_d2_fichier_historique_deux_axes_toutes_series_et_affectations(tmp_path):
    r = reglages(tmp_path)
    m, (ch,) = importer_fichier(r, FIX / "Y10_historique_deux_axes.pptx")
    assert [s["label"] for s in ch["content"]["series"]] == ["Série 1", "Série 2"]
    assert ys(ch, 0) == [1.0, 2.0, 1.5] and ys(ch, 1) == [1000.0, 2500.0, 1800.0]               # aucune série perdue
    k2 = ch["content"]["series"][1]["seriesKey"]
    assert ch["style"]["seriesStyles"][k2]["axis"] == "secondary" and "axis" not in ch["style"]["seriesStyles"][ch["content"]["series"][0]["seriesKey"]]
    assert ch["style"]["axisY2"]["format"] == {"kind": "number", "decimals": 0, "currency": None} and ch["style"]["axisY2"]["show"] is True
    assert ch["style"]["axisY"]["format"]["decimals"] == 1
    f = exporter(r, m, tmp_path, "y10_reexport")                                                  # nouvel export natif
    xml = next(sh for sh in Presentation(f).slides[0].shapes if sh.has_chart).chart._chartSpace
    assert len(xml.xpath(".//c:valAx")) == 2 and [float(v) for v in cache(xml, 1, "val")] == [1000.0, 2500.0, 1800.0]


def _deux_axes(tmp_path, series, styles, axe_y2, genre="line", nom="da"):
    r, m, ch = graphe(tmp_path, series, {"timeScale": "index", "labelFormat": "monthYear"}, genre, nom=nom)
    for k, extra in styles.items():
        ch["style"]["seriesStyles"][k].update(extra)
    ch["style"]["axisY2"] = axe_y2
    return r, m, ch


def test_d2_plusieurs_series_par_axe_noms_identiques_combine_et_formats_independants(tmp_path):
    a = [("2026-01-01", 1.0), ("2026-02-01", 2.0)]
    b = [("2026-01-01", 3.0), ("2026-02-01", 4.0)]
    c = [("2026-01-01", 1000.0), ("2026-02-01", 2500.0)]
    r, m, ch = _deux_axes(tmp_path, [a, b, c], {"s3": {"axis": "secondary", "chartType": "line"}},
                          {"show": True, "title": None, "min": None, "max": 3000.0, "format": {"kind": "currency", "decimals": 0, "currency": "USD"}}, genre="column")
    for s in ch["content"]["series"]:
        s["label"] = "Fonds"                                                                      # noms identiques, séries distinctes
    ch["style"]["axisY"]["format"] = {"kind": "percent", "decimals": 1, "currency": None}
    m2, (ch2,) = importer_fichier(r, exporter(r, m, tmp_path, "combi"))
    assert [ys(ch2, k) for k in range(3)] == [[1.0, 2.0], [3.0, 4.0], [1000.0, 2500.0]]          # les 3 séries, valeurs exactes (aucun ×100)
    st = ch2["style"]["seriesStyles"]
    k = [s["seriesKey"] for s in ch2["content"]["series"]]
    assert ch2["content"]["chartType"] == "column" and st[k[2]] .get("chartType") == "line" and st[k[2]]["axis"] == "secondary"
    assert "axis" not in st[k[0]] and "axis" not in st[k[1]]
    assert ch2["style"]["axisY"]["format"]["kind"] == "percent" and ch2["style"]["axisY2"]["format"] == {"kind": "currency", "decimals": 0, "currency": "USD"}
    assert ch2["style"]["axisY2"]["max"] == 3000.0 and ch2["style"]["axisY2"]["min"] is not None and ch2["style"]["axisY2"]["min"] <= 1000.0   # P11-30 : manuelle conservée ; minimum = échelle résolue, relue comme réglage
    m3, (ch3,) = importer_fichier(r, exporter(r, m2, tmp_path, "combi2"))                         # export → réimport → export → réimport
    assert [ys(ch3, k) for k in range(3)] == [ys(ch2, k) for k in range(3)]


def test_d2_facteur_propre_a_chaque_axe(tmp_path):
    a = [("2026-01-01", 1.0), ("2026-02-01", 2.0)]
    c = [("2026-01-01", 0.25), ("2026-02-01", 0.5)]
    r, m, ch = _deux_axes(tmp_path, [a, c], {"s2": {"axis": "secondary"}}, {"show": True, "title": None, "min": None, "max": None,
                          "format": {"kind": "number", "decimals": 2, "currency": None}}, nom="fac")
    f = exporter(r, m, tmp_path, "fac")

    def vrai_pourcent_axe_droit(cs):                                                              # fichier EXTERNE : axe droit au vrai format % Excel
        axes = cs.xpath(".//c:valAx")
        axes[1].find(C + "numFmt").set("formatCode", "0%")
    g = retoucher(f, vrai_pourcent_axe_droit, tmp_path / "fac_ext.pptx")
    _, (ch2,) = importer_fichier(r, g)
    assert ys(ch2, 0) == [1.0, 2.0] and ys(ch2, 1) == [25.0, 50.0]                               # ×100 sur l'axe droit SEULEMENT
    assert ch2["style"]["axisY"]["format"]["kind"] == "number" and ch2["style"]["axisY2"]["format"]["kind"] == "percent"


def test_d2_graphique_classique_un_seul_axe_inchange(tmp_path):
    r = reglages(tmp_path)
    _, (ch,) = importer_fichier(r, FIX / "Y1_auto.pptx")
    assert "axisY2" not in ch["style"] and not any("axis" in v or "chartType" in v for v in ch["style"]["seriesStyles"].values())
    assert ys(ch) == [1.0, 2.0, 1.5, 4.0, 3.0] and (ch["style"]["axisY"]["min"], ch["style"]["axisY"]["max"]) == (None, None)


# ------------------------------------------------------------------------------------------------------------------- D4
@pytest.mark.parametrize("devise", ["EUR", "USD", "GBP", "CHF", "JPY"])
def test_d4_devises_exportees_puis_reimportees(tmp_path, devise):
    for dec in (0, 2, 4):
        r, m, ch = graphe(tmp_path, [[("2026-01-01", 100.0), ("2026-02-01", 250.5)]], {"timeScale": "index", "labelFormat": "monthYear"}, "line", nom=f"d{devise}{dec}")
        ch["style"]["axisY"]["format"] = {"kind": "currency", "decimals": dec, "currency": devise}
        _, (ch2,) = importer_fichier(r, exporter(r, m, tmp_path, f"dev{devise}{dec}"))
        assert ch2["style"]["axisY"]["format"] == {"kind": "currency", "decimals": dec, "currency": devise}, ch2["style"]["axisY"]["format"]
        assert ys(ch2) == [100.0, 250.5]                                                          # aucune conversion monétaire


def test_d4_fichier_devise_du_precedent_zip_et_formats_nombre_points_de_base(tmp_path):
    r = reglages(tmp_path)
    _, (ch,) = importer_fichier(r, FIX / "Y9_format_devise.pptx")
    assert ch["style"]["axisY"]["format"] == {"kind": "currency", "decimals": 0, "currency": "USD"} and ys(ch) == [0.125, 12.5, -3.0, 0.0, 4.0]
    for fmt in ({"kind": "number", "decimals": 3, "currency": None}, {"kind": "bps", "decimals": 0, "currency": None}):
        r, m, ch = graphe(tmp_path, [[("2026-01-01", 25.0), ("2026-02-01", -10.0)]], {"timeScale": "index", "labelFormat": "monthYear"}, "line", nom=fmt["kind"])
        ch["style"]["axisY"]["format"] = fmt
        _, (ch2,) = importer_fichier(r, exporter(r, m, tmp_path, "f" + fmt["kind"]))
        assert ch2["style"]["axisY"]["format"] == fmt and ys(ch2) == [25.0, -10.0]


def test_d4_devise_inconnue_non_inventee(tmp_path):
    r = reglages(tmp_path)
    _, (ch,) = importer_fichier(r, _pptx_externe(tmp_path, "[$XYZ-409]#,##0", (1.0, 2.0), nom="xyz"))
    assert ch["style"]["axisY"]["format"]["kind"] == "number" and "non prise en charge" in ch["description"] and ys(ch) == [1.0, 2.0]


def test_d4_visibilite_axe_y_conservee(tmp_path):
    r = reglages(tmp_path)
    m, (ch,) = importer_fichier(r, FIX / "Y5_axe_masque.pptx")
    assert ch["style"]["axisY"]["show"] is False and (ch["style"]["axisY"]["min"], ch["style"]["axisY"]["max"]) == (0.0, 5.0)
    assert ys(ch) == [1.0, 2.0, 1.5, 4.0, 3.0]
    ch["style"]["axisY"]["show"] = True                                                           # réactivation après réimport
    _, (ch2,) = importer_fichier(r, exporter(r, m, tmp_path, "reactive"))
    assert ch2["style"]["axisY"]["show"] is True
    _, (ch3,) = importer_fichier(r, FIX / "Y1_auto.pptx")
    assert ch3["style"]["axisY"]["show"] is True                                                  # ancien graphique sans personnalisation : visible
