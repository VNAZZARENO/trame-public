"""P11-30 — fidélité des graphiques à l'export PowerPoint (11 - PHASE 11.md, BUG FEATURES N°27).

Oracle indépendant : XML réel du graphique exporté (API /export.pptx) + classeur embarqué (openpyxl) + modèle avant / après.
Référence du défaut utilisateur (données synthétiques reproduisant « POWERPOINT DE TEST(2).pptx ») : colonnes, axe X
temporel proportionnel (timeScale « time »), 30/09/2026 0,8177 · 30/10/2026 0,7628 · 30/11/2026 0,8797, axe Y automatique.
"""
import copy
import io
import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pptx import Presentation

from test_p10_11_d3_d5_export import cache, classeur, graphe
from test_p10_11_import_echelle import serie_excel
from trame import projets
from trame.export_graphiques import echelle
from trame_api import creer_app
import datetime as dt

PREUVES = os.environ.get("TRAME_P1130_PREUVES")
REF = [("2026-09-30", 0.8177), ("2026-10-30", 0.7628), ("2026-11-30", 0.8797)]
NUM1 = {"kind": "number", "decimals": 1, "currency": None}


def chart(tmp, pts, genre="column", axe_x=None, axe_y=None, kind="date", nom="g", series=None, style=None, styles_series=None):
    r, m, ch = graphe(tmp, series or [pts], {"timeScale": "time", "labelFormat": "monthYear"} if axe_x is None else axe_x, genre, nom=nom, kind=kind, style=style)
    ch["style"]["axisY"] = {"show": True, "title": None, "min": None, "max": None, "format": NUM1, **(axe_y or {})}
    for k, v in (styles_series or {}).items():
        ch["style"]["seriesStyles"][k].update(v)
    return r, m, ch


def exporter(r, m, nom=None):
    p = projets.creer(r, m, "P11-30")
    avant = copy.deepcopy(projets.lire(r, p["projectId"]))
    rep = TestClient(creer_app(r)).post(f"/api/projets/{p['projectId']}/export.pptx", json={"revision": p["trame"]["revision"], "confirmations": ["origine-indisponible"]})
    assert rep.status_code == 200, rep.text
    apres = projets.lire(r, p["projectId"])
    assert apres == avant                                            # l'export ne modifie jamais le modèle (bornes propres à l'export)
    if PREUVES and nom:
        d = Path(PREUVES) / "exports"
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{nom}.pptx").write_bytes(rep.content)
    s = Presentation(io.BytesIO(rep.content)).slides[0]
    assert not [sh for sh in s.shapes if sh.shape_type == 13]       # aucune image : graphique natif
    gf = next(sh for sh in s.shapes if sh.has_chart)
    return gf.chart._chartSpace, gf.chart.part.chart_workbook.xlsx_part.blob


def axe_y(xml, rang=0):
    a = xml.xpath(".//c:valAx")[rang]
    g = lambda t: [float(v) for v in a.xpath(f"c:scaling/c:{t}/@val")]  # noqa: E731
    return g("min"), g("max"), [float(v) for v in a.xpath("c:majorUnit/@val")]


def attendu(vals, zero=True, mini=None, maxi=None):
    bas, haut, pas = echelle(vals, zero, mini, maxi)
    return [bas], [haut], [pas]


def test_reference_utilisateur_axe_x_mensuel_colonnes_et_axe_y(tmp_path):
    r, m, ch = chart(tmp_path, REF)
    xml, wb = exporter(r, m, "reference")
    d = xml.xpath(".//c:dateAx")
    assert len(d) == 1 and not xml.xpath(".//c:catAx")                          # axe temporel réel conservé (jamais converti en texte)
    assert d[0].xpath("c:baseTimeUnit/@val") == ["months"]                      # unité déduite des observations : une colonne par mois
    assert d[0].xpath("c:numFmt/@formatCode") == ["mmm yy"]
    assert xml.xpath(".//c:barChart/c:gapWidth/@val") == ["39"]                 # 72 % de l'intervalle, comme TRAME (72 % du plus petit écart)
    assert [int(float(v)) for v in cache(xml, 0, "cat")] == [serie_excel(dt.date.fromisoformat(x)) for x, _ in REF]
    assert [float(v) for v in cache(xml, 0, "val")] == [y for _, y in REF]      # valeurs exactes
    lignes = classeur(wb)
    assert [l[1] for l in lignes[1:]] == [y for _, y in REF] and all(isinstance(l[0], dt.datetime) for l in lignes[1:])   # vraies dates
    assert axe_y(xml) == ([0.0], [1.0], [0.2]) == attendu([y for _, y in REF])   # échelle affichée dans TRAME : 0 → 1, pas 0,2


@pytest.mark.parametrize("pts,genre,unite", [
    ([("2026-01-31", 1.0), ("2026-02-28", 2.0), ("2026-05-31", 1.5)], "column", "months"),    # mois manquants : vrais écarts conservés
    ([("2026-01-15", 1.0), ("2026-01-31", 2.0), ("2026-02-28", 1.5)], "column", "days"),      # deux observations dans un même mois
    ([("2023-12-31", 1.0), ("2024-12-31", 2.0), ("2025-12-31", 1.5)], "column", "years"),     # annuel
    ([("2026-01-05", 1.0), ("2026-01-12", 2.0), ("2026-01-19", 1.5)], "column", "days"),      # hebdomadaire
    (REF, "line", "days"),                                                                      # courbes : comportement P10-11 inchangé
    (REF, "area", "days"),
])
def test_unite_de_base_deduite_des_observations(tmp_path, pts, genre, unite):
    r, m, _ = chart(tmp_path, pts, genre)
    xml, _ = exporter(r, m)
    assert xml.xpath(".//c:dateAx/c:baseTimeUnit/@val") == [unite]
    assert [float(v) for v in cache(xml, 0, "val")] == [y for _, y in pts]


def test_categories_textuelles_et_axe_par_observation_inchanges(tmp_path):
    r, m, ch = chart(tmp_path, [("Actions", 3.0), ("Obligations", 1.5), ("Monétaire", 0.5)], kind="category", axe_x={})
    xml, _ = exporter(r, m)
    assert xml.xpath(".//c:catAx") and not xml.xpath(".//c:dateAx")
    assert cache(xml, 0, "cat") == ["Actions", "Obligations", "Monétaire"]
    r, m, ch = chart(tmp_path, REF, axe_x={"timeScale": "index", "labelFormat": "monthYear"}, nom="idx")
    xml, _ = exporter(r, m)
    assert xml.xpath(".//c:catAx") and not xml.xpath(".//c:dateAx")             # axe par observation : catégories (P10-11 D5)


@pytest.mark.parametrize("pts,genre", [
    ([("2026-01-31", -0.5), ("2026-02-28", 1.2), ("2026-03-31", 0.3)], "column"),   # positif et négatif
    ([("2026-01-31", 101.0), ("2026-02-28", 104.0), ("2026-03-31", 103.0)], "line"),  # courbe : pas d'origine imposée
    ([("2026-01-31", 2.0), ("2026-02-28", 3.0), ("2026-03-31", 2.5)], "area"),
    ([("2026-01-31", 2.0), ("2026-02-28", 2.0), ("2026-03-31", 2.0)], "column"),     # constante
])
def test_axe_y_automatique_resolu_comme_trame(tmp_path, pts, genre):
    r, m, _ = chart(tmp_path, pts, genre)
    xml, _ = exporter(r, m)
    mn, mx, pas = axe_y(xml)
    assert (mn, mx, pas) == attendu([y for _, y in pts], genre != "line")
    assert mn[0] < mx[0] and pas[0] > 0
    if genre == "line":
        assert mn[0] > 0                                                           # jamais de zéro imposé à une courbe


def test_bornes_manuelles_exactes(tmp_path):
    r, m, _ = chart(tmp_path, REF, axe_y={"min": 0.5, "max": 0.95})
    mn, mx, pas = axe_y(exporter(r, m)[0])
    assert (mn, mx) == ([0.5], [0.95]) and pas == attendu([y for _, y in REF], True, 0.5, 0.95)[2]


def test_combine_et_axe_secondaire_echelles_independantes(tmp_path):
    s2 = [("2026-09-30", 120.0), ("2026-10-30", 135.0), ("2026-11-30", 128.0)]
    r, m, ch = chart(tmp_path, None, series=[REF, s2], style={"axisY2": {"show": True, "title": None, "min": None, "max": None, "format": NUM1}},
                     styles_series={"s2": {"chartType": "line", "axis": "secondary"}})
    xml, wb = exporter(r, m, "combine_y2")
    assert xml.xpath(".//c:barChart") and xml.xpath(".//c:lineChart") and len(xml.xpath(".//c:valAx")) == 2
    assert axe_y(xml, 0) == attendu([y for _, y in REF], True)
    assert axe_y(xml, 1)[:2] == attendu([y for _, y in s2], False)[:2]
    ids = {int(v) for v in xml.xpath(".//c:plotArea/*/c:axId/@val")}
    assert {int(v) for v in xml.xpath(".//c:barChart/c:axId/@val") + xml.xpath(".//c:lineChart/c:axId/@val")} <= ids
    assert xml.xpath(".//c:dateAx/c:baseTimeUnit/@val")[0] == "months"
    assert [l[1:] for l in classeur(wb)[1:]] == [[a[1], b[1]] for a, b in zip(REF, s2)]


def test_nuage_de_points_coordonnees_et_echelles(tmp_path):
    pts = [(1.0, 2.0), (3.0, 7.5), (6.0, 4.0)]
    r, m, ch = chart(tmp_path, None, genre="scatter", kind="number", axe_x={}, series=[pts])
    xml, wb = exporter(r, m, "nuage")
    assert xml.xpath(".//c:scatterChart") and len(xml.xpath(".//c:valAx")) == 2
    assert [float(v) for v in xml.xpath(".//c:ser/c:xVal//c:v/text()")] == [x for x, _ in pts]
    assert [float(v) for v in xml.xpath(".//c:ser/c:yVal//c:v/text()")] == [y for _, y in pts]
    for a in xml.xpath(".//c:valAx"):
        mn, mx = [float(v) for v in a.xpath("c:scaling/c:min/@val")], [float(v) for v in a.xpath("c:scaling/c:max/@val")]
        assert mn and mx and mn[0] < mx[0]


def test_changement_des_donnees_bornes_recalculees_a_chaque_export(tmp_path):
    r, m, ch = chart(tmp_path, REF)
    assert axe_y(exporter(r, m)[0])[:2] == ([0.0], [1.0])
    for s in ch["content"]["series"]:
        s["cachedPoints"] = [{"x": x, "y": y * 10} for x, y in REF]
    assert ch["style"]["axisY"]["min"] is None and ch["style"]["axisY"]["max"] is None   # rien n'a été figé dans le modèle
    mn, mx, _ = axe_y(exporter(r, m)[0])
    assert (mn, mx) == attendu([y * 10 for _, y in REF])[:2] and mx[0] >= 8.797


def test_graphique_vide_export_valide(tmp_path):
    r, m, ch = chart(tmp_path, [])
    xml, _ = exporter(r, m)
    mn, mx, pas = axe_y(xml)
    assert mn[0] < mx[0] and pas[0] > 0


def test_limite_documentee_colonnes_hebdomadaires_et_observation_unique(tmp_path):
    """OOXML (c:baseTimeUnit) ne connaît que jours / mois / années : des colonnes HEBDOMADAIRES gardent « days » (largeur d'un jour, donc
    fines dans PowerPoint) ; TRAME les dessine à 72 % de l'écart. Limite documentée, aucune donnée ni date altérée. Une observation
    unique reste valide (V150 : unité « days », aucune fréquence déductible d'une seule observation)."""
    pts = [("2026-01-05", 1.0), ("2026-01-12", 2.0), ("2026-01-19", 1.5)]
    r, m, _ = chart(tmp_path, pts, nom="hebdo")
    xml, wb = exporter(r, m, "colonnes_hebdomadaires_limite")
    assert xml.xpath(".//c:dateAx/c:baseTimeUnit/@val") == ["days"] and [float(v) for v in cache(xml, 0, "val")] == [y for _, y in pts]
    assert [l[1] for l in classeur(wb)[1:]] == [y for _, y in pts]
    r, m, _ = chart(tmp_path, [("2026-09-30", 0.8177)], nom="une")
    xml, _ = exporter(r, m)
    assert xml.xpath(".//c:dateAx/c:baseTimeUnit/@val") == ["days"] and axe_y(xml)[:2] == attendu([0.8177])[:2]