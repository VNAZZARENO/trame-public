"""P12-35 C1 / C2 — export PowerPoint natif : origine financière commune et ordre chronologique de l'axe.
Oracles écrits ici (croissances relatives), lus dans le classeur embarqué et les catégories du graphique, indépendants du moteur."""
import io
import os
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from pptx import Presentation
from test_p10_11_d3_d5_export import graphe
from trame import projets
from trame.synthetic_benchmarks import _duree
from trame_api import creer_app

FONDS = [("2023-03-31", 0), ("2024-03-29", .05), ("2025-03-31", .07), ("2026-03-31", .15)]
INDICE = [("2023-06-30", 0), ("2024-03-29", .02), ("2025-03-31", .06), ("2026-03-31", .09)]
COMMUNES = ["2024-03-29", "2025-03-31", "2026-03-31"]
PCT = {"kind": "percent", "percentBasis": "fraction", "decimals": 2, "currency": None}


def benchmark(base100):
    t0 = date.fromisoformat(COMMUNES[0])
    return [(d, (100 * (1 + .04 * _duree(t0, date.fromisoformat(d))) if base100 else .04 * _duree(t0, date.fromisoformat(d)))) for d in COMMUNES]


def exporter(tmp_path, series, style=None, natures=("cumulative", "cumulative"), synthetique=True, nom="p35"):
    r, m, ch = graphe(tmp_path, series, None, "line", nom=nom)
    m["calculationContract"] = "trame-calc-1"
    ch["style"]["axisY"]["format"] = dict(PCT)
    ch["style"].update(style or {})
    s = ch["content"]["series"]
    for x, n in zip(s, natures):
        if n:
            x["percentNature"] = n
    if synthetique:
        s[-1]["label"] = "Objectif (synthétique)"
        s[-1]["synthetic"] = {"type": "annual-target", "id": "objectif", "name": "Objectif", "rate": 4, "method": "linear",
                              "rule": {"kind": "fixed", "date": "2023-03-31", "reference": "2026-03-31"}, "frequency": "monthly", "anchor": "2026-07-01"}
    p = projets.creer(r, m, nom)
    rep = TestClient(creer_app(r)).post(f"/api/projets/{p['projectId']}/export.pptx",
                                        json={"revision": p["trame"]["revision"], "confirmations": ["origine-indisponible"]})
    assert rep.status_code == 200, rep.text
    dest = Path(os.environ["TRAME_P35_PROUVES"]) if os.environ.get("TRAME_P35_PROUVES") else None
    if dest:
        (dest / f"{nom}.pptx").write_bytes(rep.content)
    graph = next(sh.chart for sh in Presentation(io.BytesIO(rep.content)).slides[0].shapes if sh.has_chart)
    feuille = list(load_workbook(io.BytesIO(graph.part.chart_workbook.xlsx_part.blob)).active.iter_rows(values_only=True))[1:]
    return graph, feuille, projets.lire(r, p["projectId"])


def colonne(feuille, i):
    return [ligne[i] for ligne in feuille]


def proche(obtenu, attendu):
    assert len(obtenu) == len(attendu) and all(a is not None and abs(a - b) < 1e-9 for a, b in zip(obtenu, attendu)), (obtenu, attendu)


def test_c1_performances_recalees_sur_l_origine_commune(tmp_path):
    graph, feuille, projet = exporter(tmp_path, [FONDS, INDICE, benchmark(False)], nom="p35-c1-fractions")
    assert len(feuille) == 3                                                        # observations antérieures masquées à l'export
    proche(colonne(feuille, 1), [0, 1.07 / 1.05 - 1, 1.15 / 1.05 - 1])              # (1 + R) / (1 + R0) − 1, pas 10 % par soustraction
    proche(colonne(feuille, 2), [0, 1.06 / 1.02 - 1, 1.09 / 1.02 - 1])
    proche(colonne(feuille, 3), [v for _, v in benchmark(False)])
    s = projet["slides"][0]["elements"][0]["content"]["series"]
    assert [(p["x"], p["y"]) for p in s[0]["cachedPoints"]] == FONDS                  # données sources intactes


def test_c1_base_100_toutes_les_series_a_100(tmp_path):
    graph, feuille, _ = exporter(tmp_path, [FONDS, INDICE, benchmark(True)], {"rebase": True}, nom="p35-c1-base100")
    for i in (1, 2, 3):
        assert colonne(feuille, i)[0] == 100
    proche(colonne(feuille, 1), [100, 100 * 1.07 / 1.05, 100 * 1.15 / 1.05])
    proche(colonne(feuille, 3), [v for _, v in benchmark(True)])


def test_c1_autre_pourcentage_jamais_recale(tmp_path):
    _, feuille, _ = exporter(tmp_path, [FONDS[1:], benchmark(False)], natures=("other",), nom="p35-c1-autre")
    proche(colonne(feuille, 1), [.05, .07, .15])


@pytest.mark.parametrize("echelle", [None, "index", "time"])
def test_c2_axe_chronologique_et_valeurs_associees(tmp_path, echelle):
    style = {"axisX": {"show": True, "title": None, "format": {"kind": "date", "decimals": 1, "currency": None}, **({"timeScale": echelle} if echelle else {})}}
    _, feuille, _ = exporter(tmp_path, [FONDS, INDICE], style, natures=(None, None), synthetique=False, nom=f"p35-c2-{echelle}")
    jours = [c if isinstance(c, str) else c.date().isoformat() for c in colonne(feuille, 0)]
    if echelle is None:   # libellés texte : l'ordre suit les dates
        assert jours == ["mars 23", "juin 23", "mars 24", "mars 25", "mars 26"], jours
    else:
        assert jours == ["2023-03-31", "2023-06-30", "2024-03-29", "2025-03-31", "2026-03-31"], jours
    assert colonne(feuille, 1) == [0, None, .05, .07, .15]                          # chaque valeur reste à sa date, manque = vide
    assert colonne(feuille, 2) == [None, 0, .02, .06, .09]
