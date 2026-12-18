"""P12-12 — graphique relié à un tableau : moteur pur (Node), parité JS/Python du contrat, duplication.
Les verdicts JS et Python sont comparés sur les MÊMES projets fabriqués par le moteur JavaScript."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from trame import projets
from trame.table_chart_link import erreurs_lien_tableau

RACINE = Path(__file__).resolve().parents[1]


def _node():
    try:
        import playwright
    except ImportError:   # pragma: no cover
        pytest.skip("Playwright (et son Node) indisponible")
    node = Path(playwright.__file__).parent / "driver" / ("node.exe" if sys.platform == "win32" else "node")
    if not node.exists():   # pragma: no cover
        pytest.skip("Node de Playwright introuvable")
    return node


def _lancer(script: str) -> str:
    r = subprocess.run([str(_node()), str(RACINE / "tests" / script)], capture_output=True, text=True, encoding="utf-8", timeout=120, cwd=RACINE)
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


def test_moteur_pur_18_oracles_node():
    sortie = _lancer("p12_12_table_chart_link.js")
    assert "tests Node P12-12 : OK" in sortie


@pytest.fixture(scope="module")
def cas():
    return json.loads(_lancer("p12_12_parite_contrat.js").strip().splitlines()[-1])


def _tableLink_js(erreurs):
    return sorted(e for e in erreurs if "tableLink" in e)


def test_parite_js_python_sur_les_memes_projets(cas):
    for c in cas["cas"]:
        py = projets.erreurs(c["projet"])
        py_tl = sorted(e for e in py if "tableLink" in e)
        js_tl = _tableLink_js(c["erreursJs"])
        assert bool(py_tl) == bool(js_tl), (c["nom"], py_tl, js_tl)
        # tout autre défaut du projet (hors tableLink) doit être identique : le projet fabriqué est sinon valide
        assert [e for e in py if "tableLink" not in e] == [] and [e for e in c["erreursJs"] if "tableLink" not in e] == [], (c["nom"], py, c["erreursJs"])


def test_projet_relie_valide_des_deux_cotes(cas):
    valide = cas["cas"][0]
    assert valide["erreursJs"] == [] and projets.erreurs(valide["projet"]) == []
    chart = valide["projet"]["slides"][0]["elements"][1]
    assert [s["seriesKey"] for s in chart["content"]["series"]] == ["s1", "s2"]
    assert [p["y"] for p in chart["content"]["series"][0]["cachedPoints"]] == [12, 15, 17]


def test_refus_tableau_supprime_reste_valide(cas):
    c = next(x for x in cas["cas"] if x["nom"] == "table supprimee reste valide")
    assert c["erreursJs"] == [] and projets.erreurs(c["projet"]) == []
    chart = c["projet"]["slides"][0]["elements"][0]
    assert chart["tableLink"]["status"]["issues"][0]["code"] == "table-deleted"
    assert [x["cachedPoints"] for x in chart["content"]["series"]] == [[], []], "aucune ancienne valeur"


def test_duplication_de_projet_remappe_le_lien_js_et_python(cas):
    js = cas["copie"]
    assert js["lien"] in js["elIds"], "JS : le lien suit la copie du tableau"
    original = cas["cas"][0]["projet"]
    copie = projets.copie(original)
    ids = [e["elementId"] for e in copie["slides"][0]["elements"]]
    assert copie["slides"][0]["elements"][1]["tableLink"]["tableElementId"] == ids[0]
    assert ids[0] != original["slides"][0]["elements"][0]["elementId"]


def test_validateur_python_refus_directs():
    base = {"kind": "chart", "content": {"series": []}, "bindings": []}
    lien = {"version": 1, "tableElementId": "el-1", "cells": {"r1": ["cA"]}, "orientation": "columns", "headers": True,
            "headerKey": None, "axisKey": None, "seriesOff": [], "names": {}, "kinds": {}, "keys": {}}
    sortie = []
    erreurs_lien_tableau({**base, "tableLink": lien}, sortie.append)
    assert sortie == []
    for mutation in ({"orientation": "x"}, {"cells": {}}, {"version": 2}, {"zzz": 1}, {"names": {"a": "x" * 121}}):
        sortie = []
        erreurs_lien_tableau({**base, "tableLink": {**lien, **mutation}}, sortie.append)
        assert sortie, mutation
    sortie = []
    erreurs_lien_tableau({**base, "excelLink": {}, "tableLink": lien}, sortie.append)
    assert any("Excel" in m for m in sortie)


def test_export_pptx_natif_du_graphique_relie_lit_les_valeurs_materialisees(cas, tmp_path):
    """Le graphique relié s'exporte comme un graphique ordinaire : catégories et valeurs = cachedPoints matérialisés ;
    une cellule absente reste VIDE (jamais 0) ; modifier le tableau puis rematérialiser change l'export."""
    import io

    from fastapi.testclient import TestClient
    from pptx import Presentation

    from config import Settings
    from trame_api import creer_app

    r = Settings(data_dir=tmp_path / "data", dataloader_url="http://127.0.0.1:9/api", export_pptx=True)
    (r.data_dir / "images").mkdir(parents=True, exist_ok=True)
    projet = json.loads(json.dumps(cas["cas"][0]["projet"]))
    projet["slides"][0]["elements"][0]["content"]["rows"][1]["cells"]["cB"]["value"] = None   # r2/DATA 1 absente : doit rester vide
    chart = projet["slides"][0]["elements"][1]
    chart["content"]["series"][0]["cachedPoints"][1]["y"] = None   # ce que la matérialisation produit pour une cellule vide
    cree = projets.creer(r, projet, "Graphique relie synthetique")
    p = projets.lire(r, cree["projectId"])
    rep = TestClient(creer_app(r)).post(f"/api/projets/{p['projectId']}/export.pptx",
                                        json={"revision": p["trame"]["revision"], "confirmations": ["origine-indisponible"]})
    assert rep.status_code == 200, rep.text
    graphiques = [sh for sh in Presentation(io.BytesIO(rep.content)).slides[0].shapes if sh.has_chart]
    assert len(graphiques) == 1
    plot = graphiques[0].chart.plots[0]
    assert list(plot.categories) == ["Lundi", "Mardi", "Mercredi"]
    series = {s.name: list(s.values) for s in plot.series}
    assert series["DATA 1"] == [12, None, 17], series          # trou conservé : jamais remplacé par zéro
    assert series["DATA 2"] == [15, 15, 19], series


def test_export_pptx_source_indisponible_confirmation_et_aucune_ancienne_valeur(cas, tmp_path):
    import io

    from fastapi.testclient import TestClient
    from pptx import Presentation

    from config import Settings
    from trame_api import creer_app

    r = Settings(data_dir=tmp_path / "data", dataloader_url="http://127.0.0.1:9/api", export_pptx=True)
    (r.data_dir / "images").mkdir(parents=True, exist_ok=True)
    c = next(x for x in cas["cas"] if x["nom"] == "table supprimee reste valide")
    cree = projets.creer(r, json.loads(json.dumps(c["projet"])), "Source indisponible")
    p = projets.lire(r, cree["projectId"])
    client, url = TestClient(creer_app(r)), f"/api/projets/{p['projectId']}/export.pptx"
    refus = client.post(url, json={"revision": p["trame"]["revision"], "confirmations": []})
    assert refus.status_code != 200 and "source-tableau-indisponible" in refus.text, refus.text
    rep = client.post(url, json={"revision": p["trame"]["revision"], "confirmations": ["source-tableau-indisponible"]})
    assert rep.status_code == 200, rep.text
    [g] = [sh for sh in Presentation(io.BytesIO(rep.content)).slides[0].shapes if sh.has_chart]
    assert [v for s in g.chart.plots[0].series for v in s.values if v is not None] == []
