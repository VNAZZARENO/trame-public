"""Objets Query, lot 2 : graphiques Visualize de Query convertis en graphiques Trame natifs.

Sans réseau : sorties réelles de Query (GET /api/jobs/{id}/chart) enregistrées le 10/12/2026 sur une copie de la base
Query, FUND_A au 30/11/2026, dans tests/fixtures/query/graphiques/. Query est simulé par un transport httpx pour le client.
"""
import copy
import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from trame import projets
from trame import query_graphiques as G
from trame import query_source as Q

FX = Path(__file__).parent / "fixtures" / "query" / "graphiques"
DEFS = json.loads((FX / "definitions.json").read_text(encoding="utf-8"))


def _res(nom):
    return json.loads((FX / f"{nom}.json").read_text(encoding="utf-8"))


def _el(nom, gid):
    d = copy.deepcopy(DEFS[gid])
    return Q.construire_graphique(d["saved"], {"asOf": "2026-11-30", "fonds": ["FUND_A"]}, d["definition"], _res(nom), "2026-11-30")


def _erreurs(el):
    el = {k: v for k, v in el.items() if k != "_notes"}
    p = projets.vierge("t")
    p["slides"][0]["elements"] = [el]
    return projets.erreurs(p)


TOP5, PAYS, DEVISE, CAPI, ESG, HISTO, TOP10, LOG = ("9bee3778a0", "48fb546984", "2fba2de632", "526bd35c61", "4ff6194a97",
                                                     "207b10f8f3", "67884f4d99", "1204015d5c")


# ── conversion des 5 types ───────────────────────────────────────────────────────────────────────────────────────────

def test_barres_top5_en_colonnes_poids_en_points():
    el = _el("top5_test", TOP5)
    c, st = el["content"], el["style"]
    assert c["chartType"] == "column" and c["xKind"] == "category" and len(c["series"]) == 1
    pts = c["series"][0]["cachedPoints"]
    assert len(pts) == 5 and pts[0]["y"] == max(p["y"] for p in pts) and isinstance(pts[0]["x"], str)
    assert st["axisY"]["format"] == {"kind": "percent", "decimals": 1, "currency": None}       # poids en points : 7,45 %
    assert "percentBasis" not in json.dumps(st) and st["showLegend"] is False
    assert el["queryLink"]["kind"] == "chart" and el["queryLink"]["source"]["type"] == "graphique"
    assert el["queryLink"]["mapping"]["series"] == [[c["series"][0]["label"], c["series"][0]["seriesKey"]]]
    assert _erreurs(el) == []


def test_camembert_en_anneau_autres_gardes():
    el = _el("pays_test", PAYS)
    c, st = el["content"], el["style"]
    assert c["chartType"] == "doughnut" and c["series"] == [] and len(c["slices"]) == 9
    autres = next(p for p in c["slices"] if p["label"] == "Autres")
    assert st["sliceStyles"][autres["sliceKey"]]["color"] == G.AUTRE
    assert len({s["color"] for s in st["sliceStyles"].values()}) == 9 and st["dataLabels"]["content"] == "percent"
    assert st["pie"]["holeRatio"] == 0.55 and el["_notes"] == ["8 catégories regroupées dans « Autres »"]
    assert _erreurs(el) == []


def test_barres_empilees_et_courbe_avec_tendance():
    el = _el("capi_empile", CAPI)
    assert el["style"]["stacking"] == "stacked" and len(el["content"]["series"]) == 5 and _erreurs(el) == []
    el = _el("top10_tendance_peq", TOP10)
    s = el["content"]["series"]
    assert el["content"]["chartType"] == "line" and el["content"]["xKind"] == "date" and len(s) == 2
    assert s[1]["label"].endswith("· tendance") and el["style"]["seriesStyles"][s[1]["seriesKey"]]["color"] == G.AUTRE
    assert el["style"]["axisX"]["timeScale"] == "time" and _erreurs(el) == []


def test_nuage_et_histogramme():
    el = _el("esg_nuage_peq", ESG)
    c, st = el["content"], el["style"]
    assert c["chartType"] == "scatter" and c["xKind"] == "number" and all(isinstance(p["x"], float) for p in c["series"][0]["cachedPoints"])
    tendance = st["seriesStyles"][c["series"][-1]["seriesKey"]]
    assert tendance["showLine"] is True and tendance["showMarkers"] is False
    assert any("Étiquettes des points" in n for n in el["_notes"]) and _erreurs(el) == []
    el = _el("histo_peq", HISTO)
    c = el["content"]
    assert c["chartType"] == "column" and el["style"]["gapWidthPct"] == 5 and c["series"][0]["cachedPoints"][0]["x"].startswith("[")
    assert c["series"][0]["cachedPoints"][-1]["x"].endswith("]") and el["style"]["axisY"]["format"]["kind"] == "percent"
    assert _erreurs(el) == []


def _export(**kw):
    base = {"format": 1, "type": "line", "options": {"area": False, "base100": True, "trend": None}, "notes": [], "stats": [],
            "x": {"col": "date", "kind": "date", "bucket": None, "unit": None}, "categories": ["2026-10-30", "2026-11-30"],
            "series": [{"name": "FUND_A", "role": "measure", "unit": "index", "values": [100.0, 110.0], "raw": [50.0, 55.0], "raw_unit": "eur"}],
            "unit": "index", "y": {"label": "", "unit": "index"}}
    base.update(kw)
    return base


def test_base_100_valeurs_brutes_et_base_100_de_trame():
    g = G.convertir(_export())
    assert g["style"]["rebase"] is True and [p["y"] for p in g["series"][0]["points"]] == [50.0, 55.0]
    tendance = {"name": "FUND_A · tendance", "role": "trend", "of": "FUND_A", "unit": "index", "values": [100.0, 110.0]}
    g = G.convertir(_export(series=_export()["series"] + [tendance]))
    assert "rebase" not in g["style"] and g["series"][0]["points"][1]["y"] == 110.0 and "Base 100 calculée par Query" in g["notes"][0]
    g = G.convertir(_export(options={"area": True, "base100": False, "trend": None}))
    assert g["chartType"] == "area" and [p["y"] for p in g["series"][0]["points"]] == [100.0, 110.0]
    g = G.convertir(_export(type="bar", options={"stack": "percent", "horizontal": True}, x={"kind": "category"}, categories=["A", "B"],
                            series=[{"name": "s", "role": "measure", "values": [40.0, 60.0], "raw": [4.0, 6.0], "unit": "percent"}]))
    assert g["chartType"] == "bar" and g["style"]["stacking"] == "percent" and g["series"][0]["points"][0] == {"x": "A", "y": 4.0}


# ── refus explicites ─────────────────────────────────────────────────────────────────────────────────────────────────

def test_refus_explicites():
    assert "logarithmique" in G.refus(_res("nuage_log")["chart"])
    assert "Histogrammes superposés" in G.refus(_res("histo_superposes")["chart"])
    six = [{"name": f"F{i}", "role": "measure", "values": [1.0, 2.0]} for i in range(6)]
    assert G.refus(_export(series=six)).startswith("6 séries : Trame en trace 5 au plus")
    tend = six[:5] + [{"name": "t", "role": "trend", "of": "F0", "values": [1.0, 2.0]}]
    assert "(tendances comprises)" in G.refus(_export(series=tend))
    pie = {"format": 1, "type": "pie", "options": {"donut": False}, "categories": [str(i) for i in range(13)],
           "series": [{"name": "p", "role": "measure", "values": [1.0] * 13}], "unit": "number"}
    assert "13 parts" in G.refus(pie)
    assert "bulles" in G.refus({"format": 1, "type": "scatter", "options": {"size": "encours"}, "series": []})
    assert "format inconnu" in G.refus(_export(format=2))
    assert G.refus(_export(categories=[])) == "Aucune donnée à tracer."
    with pytest.raises(G.RefusGraphique, match="logarithmique"):
        G.convertir(_res("nuage_log")["chart"])


# ── actualisation : séries suivies par leur nom, mise en forme gardée ────────────────────────────────────────────────

def _deux_series(a=("FUND_A", "FUND_B")):
    return _export(options={"area": False, "base100": False, "trend": None},
                   series=[{"name": n, "role": "measure", "values": [1.0, 2.0], "unit": "number"} for n in a])


def test_fusion_garde_styles_par_nom_type_choisi_et_libelles():
    g = G.convertir(_deux_series())
    content, style, mapping = G.construire(g)
    el = {"content": content, "style": style, "queryLink": {"mapping": mapping}}
    k_psc = dict(mapping["series"])["FUND_B"]
    el["style"]["seriesStyles"][k_psc]["color"] = "#123456"            # mise en forme dans Trame
    el["content"]["chartType"] = "column"                              # courbe changée en colonnes dans Trame
    next(s for s in el["content"]["series"] if s["seriesKey"] == k_psc)["label"] = "Small caps"
    c2, s2, m2 = G.fusionner(el, G.convertir(_deux_series(("FUND_B", "FUND_C"))), reprise=False)
    assert c2["chartType"] == "column" and dict(m2["series"])["FUND_B"] == k_psc and s2["seriesStyles"][k_psc]["color"] == "#123456"
    assert next(s for s in c2["series"] if s["seriesKey"] == k_psc)["label"] == "Small caps"
    k_pbh = dict(m2["series"])["FUND_C"]
    assert k_pbh not in (k_psc,) and s2["seriesStyles"][k_pbh]["color"] not in ("#123456",) and len(s2["seriesStyles"]) == 2
    c3, s3, _ = G.fusionner(el, G.convertir(_deux_series()), reprise=True)    # graphique changé dans Query : son type revient
    assert c3["chartType"] == "line"


def test_fusion_camembert_par_libelle():
    g = G.convertir(_res("pays_test")["chart"])
    content, style, mapping = G.construire(g)
    el = {"content": content, "style": style, "queryLink": {"mapping": mapping}}
    k_fr = dict(mapping["slices"])["FR"]
    style["sliceStyles"][k_fr]["color"] = "#0000FF"
    autre = copy.deepcopy(_res("pays_test")["chart"])
    autre["categories"] = ["DE", "FR", "Autres"]
    autre["series"][0]["values"] = [10.0, 20.0, 70.0]
    c2, s2, m2 = G.fusionner(el, G.convertir(autre), reprise=False)
    assert dict(m2["slices"])["FR"] == k_fr and s2["sliceStyles"][k_fr]["color"] == "#0000FF" and len(c2["slices"]) == 3


# ── client : insertion, actualisation, reprise ───────────────────────────────────────────────────────────────────────

class FauxQuery:
    def __init__(self):
        self.runs, self.envois, self.resultat = 0, [], _res("top5_test")
        self.saved = copy.deepcopy(DEFS[TOP5]["saved"])

    def __call__(self, req: httpx.Request) -> httpx.Response:
        p = req.url.path
        if p == "/api/viz/run":
            self.runs += 1
            self.envois.append(json.loads(req.content))
            return httpx.Response(202, json={"job_id": f"j{self.runs}"})
        if p.endswith("/chart"):
            return httpx.Response(200, json=self.resultat)
        if p.startswith("/api/jobs/"):
            return httpx.Response(200, json={"status": "done", "elapsed_s": 0.1})
        if p == f"/api/viz/saved/{TOP5}":
            return httpx.Response(200, json=self.saved)
        rid = DEFS[TOP5]["saved"]["viz"]["data"]["query"]["id"]
        if p == f"/api/saved/{rid}":
            return httpx.Response(200, json={"id": rid, "name": "Top", "query": DEFS[TOP5]["definition"]["requetes"][rid]})
        return httpx.Response(404, json={"detail": "inconnu"})


@pytest.fixture
def query(monkeypatch):
    Q.vider_memoire()
    faux = FauxQuery()
    monkeypatch.setattr(Q, "_client", lambda reglages, delai=30.0: httpx.Client(base_url="http://q", transport=httpx.MockTransport(faux)))
    yield faux
    Q.vider_memoire()


REG = SimpleNamespace(query_url="http://q")
CTX = {"pitAnchor": None, "fondsSlide": "FUND_A"}


def test_insertion_actualisation_reprise(query):
    el = Q.nouveau_graphique(REG, {"graphiqueId": TOP5, "params": {"asOf": "2026-11-30", "fonds": "presentation"}, "contexte": CTX})
    env = query.envois[0]
    assert env["overrides"] == {"as_of": "2026-11-30", "fonds": ["FUND_A"]} and list(env["inline"]) == [env["data"]["query"]["id"]]
    assert "_notes" not in el and _erreurs(el) == []
    assert el["queryLink"]["source"]["revision"] == DEFS[TOP5]["saved"]["revision"]
    assert el["queryLink"]["lastRefresh"]["revision"] == Q.empreinte_graphique(el["queryLink"]["definition"])
    r = Q.actualiser(REG, el, CTX)                                      # même graphique, même date : mémoire
    assert r["fromCache"] and query.runs == 1
    query.saved["viz"]["chart"]["horizontal"] = True                   # modifié dans Query
    r = Q.actualiser(REG, el, CTX)
    assert r["element"]["content"]["chartType"] == "column"            # définition figée : rien ne change sans geste
    r = Q.actualiser(REG, el, CTX, reprendre=True, forcer=True)
    assert query.envois[-1]["chart"]["horizontal"] is True and r["element"]["queryLink"]["definition"]["viz"]["chart"]["horizontal"] is True
    assert r["element"]["content"]["chartType"] == "column"            # la sortie enregistrée reste verticale : type issu de Query
    query.resultat = _res("nuage_log")
    with pytest.raises(Q.QueryRefus, match="dernières valeurs gardées"):
        Q.actualiser(REG, el, CTX, forcer=True)
    with pytest.raises(Q.QueryRefus, match="logarithmique"):
        Q.nouveau_graphique(REG, {"graphiqueId": TOP5, "params": {"asOf": "2026-11-30", "fonds": "requete"}, "contexte": CTX})
    a = Q.apercu_graphique(REG, TOP5, {"asOf": "2026-11-30", "fonds": "requete"}, CTX)
    assert a["element"] is None and "logarithmique" in a["refus"]


# ── contrat : parité avec contrats.js ────────────────────────────────────────────────────────────────────────────────

ABIMAGES = [lambda el: None,
            lambda el: el["queryLink"]["source"].update(type="requete"),
            lambda el: el["queryLink"].update(kind="table"),
            lambda el: el["queryLink"]["definition"].update(requetes={}),
            lambda el: el["queryLink"]["definition"]["viz"]["chart"].update(type="radar"),
            lambda el: el["queryLink"].update(definition={"steps": [1]}),
            lambda el: el["queryLink"]["mapping"]["series"].append(["Autre", "s9"]),
            lambda el: el["queryLink"]["mapping"].update(series=[], slices=[]),
            lambda el: el["queryLink"]["mapping"].update(columns=[]),
            lambda el: el["queryLink"].update(free={"columns": [], "orphans": []}),
            lambda el: el.update(excelLink={"automationId": "axl-1"})]


@pytest.mark.parametrize("i", range(1, len(ABIMAGES)))
def test_contrat_graphique_refuse(i):
    el = _el("top5_test", TOP5)
    ABIMAGES[i](el)
    assert any("queryLink" in e for e in _erreurs(el)), i


def test_parite_du_contrat_graphique_avec_le_navigateur(tmp_path):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node absent")
    cas = []
    for nom, gid in (("top5_test", TOP5), ("pays_test", PAYS)):
        for abimer in ABIMAGES:
            el = _el(nom, gid)
            el.pop("_notes")
            abimer(el)
            p = projets.vierge("t")
            p["projectId"] = "prj-parite"
            p["slides"][0]["elements"] = [el]
            cas.append(p)
    f = tmp_path / "cas.json"
    f.write_text(json.dumps(cas, ensure_ascii=False), encoding="utf-8")
    racine = Path(__file__).resolve().parents[1]
    js = json.loads(subprocess.run([node, str(racine / "tests" / "query_contrat_parite.js"), str(racine), str(f)],
                                   capture_output=True, text=True, timeout=60, check=True).stdout)
    for i, p in enumerate(cas):
        py = [e for e in projets.erreurs(p) if "queryLink" in e]
        assert sorted(py) == sorted(js[i]), (i, py, js[i])
        assert (i % len(ABIMAGES) == 0) == (py == []), (i, py)


def test_verrou_du_graphique_dans_le_navigateur(tmp_path):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node absent")
    p = projets.vierge("t")
    el = _el("capi_empile", CAPI)
    el.pop("_notes")
    p["slides"][0]["elements"] = [el]
    f = tmp_path / "p.json"
    f.write_text(json.dumps(p, ensure_ascii=False), encoding="utf-8")
    racine = Path(__file__).resolve().parents[1]
    r = json.loads(subprocess.run([node, str(racine / "tests" / "query_verrou_graphique.js"), str(racine), str(f)],
                                  capture_output=True, text=True, timeout=60, check=True).stdout)
    assert r.pop("collect") == 1
    autorises = {"libelle", "typeCourbes", "couleur", "titre", "objetSupprime"}
    for geste, msg in r.items():
        assert (msg is None) == (geste in autorises), (geste, msg)
    assert "fenêtre Query" in r["liaisonModifiee"] and "graphique Visualize" in r["valeur"]
