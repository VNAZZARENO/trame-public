"""P6-26 (E9) — graphiques exportés en graphiques PowerPoint NATIFS avec classeur intégré : types (combiné et axe
secondaire, empilé, nuage, courbe datée, aires empilées, barres, camembert, anneau), séries et catégories, échelles
identiques au Workspace (parité Edge de computeScale et formatCategory), formats, couleurs, marqueurs, étiquettes,
point absent = cellule VIDE (jamais 0), aucun style hérité du thème. Données synthétiques."""
from __future__ import annotations

import functools
import io
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import openpyxl
import pytest
from pptx import Presentation
from pptx.oxml.ns import qn

from conftest import fixture_projet
from trame import export_graphiques as G

RACINE = Path(__file__).resolve().parents[2]


def sans_demi(projet):
    for s in projet["slides"]:
        s["elements"] = [e for e in s["elements"] if not ((e.get("style") or {}).get("pie") or {}).get("arc") == "half"]
    return projet


def exporter(client, enregistrer):
    p = enregistrer(sans_demi(fixture_projet()))
    rep = client.post(f"/api/projets/{p['projectId']}/export.pptx", json={"revision": p["trame"]["revision"]})
    assert rep.status_code == 200, rep.text
    prs = Presentation(io.BytesIO(rep.content))
    return p, [(f"{sh.name}|{i}", sh) for i, s in enumerate(prs.slides) for sh in s.shapes if sh.has_chart]


def graphe(gr, nom):
    return next(sh for k, sh in gr if k.startswith(nom + "|"))


def classeur(sh):
    return openpyxl.load_workbook(io.BytesIO(sh.chart.part.chart_workbook.xlsx_part.blob)).worksheets[0]


def test_types_natifs_et_classeurs(client, enregistrer):
    p, gr = exporter(client, enregistrer)
    assert len(gr) == 8
    xml = lambda sh: sh.chart._chartSpace
    combo = [sh for k, sh in gr if k.startswith("Nouveau graphique|2")]
    pa = xml(combo[0]).find(".//" + qn("c:plotArea"))
    assert [n.tag.split("}")[1] for n in pa if n.tag.endswith("Chart")] == ["barChart", "lineChart"]   # combiné
    vals = pa.findall(qn("c:valAx"))
    assert len(vals) == 2 and vals[1].find(qn("c:axPos")).get("val") == "r" and vals[1].find(qn("c:crosses")).get("val") == "max"
    empile = xml(combo[1]).find(".//" + qn("c:barChart"))
    assert empile.find(qn("c:grouping")).get("val") == "stacked" and empile.find(qn("c:overlap")).get("val") == "100"
    assert xml(combo[2]).find(".//" + qn("c:scatterChart")) is not None
    assert xml(graphe(gr, "Graphique area")).find(".//" + qn("c:areaChart")).find(qn("c:grouping")).get("val") == "stacked"
    barres = xml(graphe(gr, "Graphique bar"))
    assert barres.find(".//" + qn("c:barDir")).get("val") == "bar"
    assert barres.find(".//" + qn("c:catAx")).find(qn("c:scaling")).find(qn("c:orientation")).get("val") == "maxMin"   # 1re catégorie en haut
    assert xml(graphe(gr, "Graphique pie")).find(".//" + qn("c:pieChart")) is not None
    anneau = xml(graphe(gr, "Graphique doughnut")).find(".//" + qn("c:doughnutChart"))
    assert anneau.find(qn("c:holeSize")).get("val") == "60" and anneau.find(qn("c:firstSliceAng")).get("val") == "30"
    # aucun style de thème : pas de c:style, couleurs explicites, chartSpace sans contour ni coins arrondis
    for _, sh in gr:
        cs = xml(sh)
        assert cs.find(qn("c:style")) is None and cs.find(qn("c:roundedCorners")).get("val") == "0"
        assert cs.find(qn("c:spPr")).find(qn("a:ln")).find(qn("a:noFill")) is not None


def test_point_absent_cellule_vide_et_libelles_de_dates(client, enregistrer):
    p, gr = exporter(client, enregistrer)
    ws = classeur(graphe(gr, "Graphique line"))
    lignes = list(ws.iter_rows(values_only=True))
    assert [l[0] for l in lignes[1:7]] == ["janv 26", "févr 26", "mars 26", "avr 26", "mai 26", "juin 26"]   # libellés TRAME
    assert lignes[3][2] is None                                    # « Indice » sans point en mars : cellule VIDE, jamais 0
    assert lignes[2][2] == 100.8 and lignes[1][1] == 100
    cs = graphe(gr, "Graphique line").chart._chartSpace
    assert cs.find(".//" + qn("c:dispBlanksAs")).get("val") == "span"   # le Workspace relie les points présents
    ser = cs.findall(".//" + qn("c:ser"))
    assert ser[0].find(qn("c:marker")).find(qn("c:symbol")).get("val") == "circle"
    assert ser[1].find(qn("c:marker")).find(qn("c:symbol")).get("val") == "none"
    assert ser[0].find(qn("c:spPr")).find(qn("a:ln")).get("w") == str(int(2.5 * 12700))
    deleted = [int(d.find(qn("c:idx")).get("val")) for d in ser[0].find(qn("c:dLbls")).findall(qn("c:dLbl"))]
    assert deleted == [0, 1, 2, 3, 4]                              # étiquette du dernier point seulement


def test_echelles_formats_et_couleurs_comme_le_workspace(client, enregistrer):
    p, gr = exporter(client, enregistrer)
    cs = graphe(gr, "Graphique line").chart._chartSpace
    va = cs.find(".//" + qn("c:valAx"))
    sc = va.find(qn("c:scaling"))
    # P11-30 (remplace P10-12) : axe Y automatique = échelle résolue par TRAME écrite (bornes et intervalle), identique à l'affichage
    assert float(sc.find(qn("c:min")).get("val")) < float(sc.find(qn("c:max")).get("val")) and float(va.find(qn("c:majorUnit")).get("val")) > 0
    assert va.find(qn("c:numFmt")).get("formatCode") == "#,##0.0"
    barres = graphe(gr, "Graphique bar").chart._chartSpace
    assert barres.find(".//" + qn("c:valAx")).find(qn("c:numFmt")).get("formatCode") == '#,##0.0" %"'   # % en points, jamais ×100
    ser = barres.find(".//" + qn("c:ser"))
    assert ser.find(qn("c:spPr")).find(qn("a:solidFill")).find(qn("a:srgbClr")).get("val") == "2A78D6"
    assert ser.find(qn("c:dLbls")).find(qn("c:dLblPos")).get("val") == "outEnd"
    camembert = graphe(gr, "Graphique pie").chart._chartSpace
    dls = camembert.find(".//" + qn("c:dLbls"))
    assert dls.find(qn("c:showPercent")).get("val") == "1" and dls.find(qn("c:numFmt")).get("formatCode") == '0" "%'
    couleurs = [d.find(qn("c:spPr")).find(qn("a:solidFill")).find(qn("a:srgbClr")).get("val") for d in camembert.findall(".//" + qn("c:dPt"))]
    assert couleurs == ["2A78D6", "1BAF7A", "EDA100"]


class _Silencieux(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def test_parite_echelles_et_categories_avec_chart_render():
    """computeScale et formatCategory du navigateur = port Python (échelles et libellés des graphiques exportés)."""
    sync_api = pytest.importorskip("playwright.sync_api")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Silencieux, directory=str(RACINE)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    pw = sync_api.sync_playwright().start()
    try:
        nav = pw.chromium.launch(channel="msedge")
    except Exception as exc:
        pw.stop()
        pytest.skip(f"Edge indisponible : {exc}")
    page = nav.new_page()
    page.goto(f"http://127.0.0.1:{srv.server_address[1]}/tests/contrat_poc2/page_contrat.html")
    page.wait_for_function("() => window.DeckMaker && DeckMaker.utils")
    page.add_script_tag(url="/static/js/atelier/chart-render.js")
    page.wait_for_function("() => DeckMaker.workspace && DeckMaker.workspace.charts")
    cas = [([100, 106], False, None, None), ([98.2, 106], True, None, None), ([-3.5, 12.25], True, None, None), ([0.001, 0.009], False, None, None),
           ([5, 5], False, None, None), ([40, 81], True, 0, None), ([2.1, 5.2], False, None, 6), ([-120, -30], True, None, None)]
    dates = ["2026-01-31", "2026-02-28", "2026-03-31", "2026-04-30", "2026-05-31", "2026-06-30", "2026-07-31", "2026-08-31", "2026-09-30",
             "2026-10-31", "2026-11-30", "2026-12-31", "Europe", 12]
    js = page.evaluate("""a => ({s: a.c.map(c => { const r = DeckMaker.workspace.charts.computeScale(c[0], c[1], c[2], c[3]);
        return [r.min, r.max, r.ticks.length > 1 ? r.ticks[1] - r.ticks[0] : null]; }),
        d: a.d.map(x => DeckMaker.workspace.charts.formatCategory(x, typeof x === 'string' && /^\\d/.test(x) ? 'date' : 'category', {format: {kind: 'date'}}))})""",
                       {"c": cas, "d": dates})
    nav.close()
    pw.stop()
    srv.shutdown()
    for (vals, zero, mn, mx), (lo, hi, pas) in zip(cas, js["s"]):
        py = G.echelle(vals, zero, mn, mx)
        assert abs(py[0] - lo) < 1e-9 and abs(py[1] - hi) < 1e-9 and (pas is None or abs(py[2] - pas) < 1e-9), (vals, py, (lo, hi, pas))
    for x, attendu in zip(dates, js["d"]):
        genre = "date" if isinstance(x, str) and x[:1].isdigit() else "category"
        assert G.libelle_categorie(x, genre, {"format": {"kind": "date"}}) == attendu, (x, attendu)
