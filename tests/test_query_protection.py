"""Données MANDATES : jeton relayé à Query, refus remonté, jamais de résultat protégé en mémoire."""
import json
import threading
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from trame import query_source as Q

JETON = "mandates.9999999999." + "a" * 64
REFUS = {"detail": "Données MANDATES : mot de passe demandé.", "code": "gsm_verrouille"}
DEF = {"name": "Portefeuille", "as_of": "latest", "steps": [{"type": "source", "source": "gsm_positions", "params": {"numero": "0001"}}]}
SAVED = {"id": "q1", "name": "Portefeuille", "groupe": "Essai", "description": "", "reference": False, "revision": Q.empreinte(DEF),
         "updated_at": "x", "query": DEF, "protection": ["mandates"]}
COLS = [{"col": "code", "header": "ISIN"}, {"col": "valorisation", "header": "Valorisation"}, {"col": "poids", "header": "Poids"}]
CTX = {"pitAnchor": None, "fondsSlide": None}


def resultat(lignes, protection=("mandates",)):
    return {"columns": [{"name": "code", "dtype": "str"}, {"name": "valorisation", "dtype": "float"}, {"name": "poids", "dtype": "float"}],
            "rows": [list(l) for l in lignes], "n_rows": len(lignes), "truncated": False, "warnings": [],
            "provenance": [{"scope": "", "served_date": "2026-11-27"}], "protection": list(protection)}


class FauxQuery:
    def __init__(self):
        self.jetons, self.runs, self.resultat, self.expire_en_route, self.gsm_en_panne = [], 0, resultat([("A", 10.0, 60.0), ("B", 5.0, 40.0)]), False, False

    def __call__(self, req):
        p = req.url.path
        if p == "/api/saved/q1":
            return httpx.Response(200, json=SAVED)
        self.jetons.append(req.headers.get("x-mandates-token"))
        if self.gsm_en_panne:
            return httpx.Response(503, json={"detail": "MANDATES ne répond pas : données MANDATES indisponibles."})
        if self.resultat["protection"] and self.jetons[-1] != JETON:
            return httpx.Response(401, json=REFUS)
        if p == "/api/run":
            self.runs += 1
            return httpx.Response(202, json={"job_id": "j"})
        if p.endswith("/data"):
            return httpx.Response(200, json=self.resultat)
        if self.expire_en_route:
            return httpx.Response(200, json={"status": "error", "error": REFUS["detail"], "error_code": "gsm_verrouille"})
        return httpx.Response(200, json={"status": "done", "error": None, "elapsed_s": 0.1})


@pytest.fixture
def query(monkeypatch):
    Q.vider_memoire()
    faux = FauxQuery()
    monkeypatch.setattr(Q, "_client", lambda liaison, delai=30.0: httpx.Client(base_url="http://q", transport=httpx.MockTransport(faux)))
    yield faux
    Q.vider_memoire()


REG = SimpleNamespace(query_url="http://q")
OUVERT, FERME = Q.liaison(REG, JETON), Q.liaison(REG, None)


def test_liaison_filtre_la_forme_et_ne_montre_pas_le_jeton():
    assert OUVERT.jeton == JETON and JETON not in repr(OUVERT)
    for mauvais in (None, "", "x", JETON + "\r\nA: b", 3):
        assert Q.liaison(REG, mauvais).jeton is None


def test_jeton_relaye_et_rien_en_memoire(query):
    for _ in range(2):
        assert Q.executer(OUVERT, DEF)["from_cache"] is False
    assert query.runs == 2 and set(query.jetons) == {JETON} and Q._MEMOIRE == {}
    with pytest.raises(Q.QueryVerrouille):
        Q.executer(FERME, DEF)


def test_resultat_libre_toujours_en_memoire(query):
    query.resultat = resultat([("A", 1.0, 100.0)], protection=())
    Q.executer(FERME, DEF)
    assert Q.executer(FERME, DEF)["from_cache"] and query.runs == 1


def test_demandes_simultanees_chacune_avec_son_jeton(query):
    sorties = []

    def lire(liaison):
        try:
            sorties.append(Q.executer(liaison, DEF)["n_rows"])
        except Q.QueryVerrouille:
            sorties.append("verrou")
    fils = [threading.Thread(target=lire, args=(l,)) for l in (OUVERT, FERME, OUVERT, FERME)]
    [f.start() for f in fils]
    [f.join(10) for f in fils]
    assert sorted(map(str, sorties)) == ["2", "2", "verrou", "verrou"]


def test_expiration_en_cours_de_job_et_gsm_en_panne(query):
    query.expire_en_route = True
    with pytest.raises(Q.QueryVerrouille):
        Q.executer(OUVERT, DEF)
    query.gsm_en_panne = True
    with pytest.raises(Q.QueryIndisponible, match="MANDATES ne répond pas"):
        Q.executer(OUVERT, DEF)


def test_routes(query, tmp_path):
    from config import Settings
    from trame_api import creer_app
    c = TestClient(creer_app(Settings(data_dir=tmp_path, query_url="http://q")))
    corps = {"requeteId": "q1", "contexte": CTX}
    r = c.post("/api/query/apercu", json=corps)
    assert r.status_code == 401 and r.json() == REFUS
    r = c.post("/api/query/apercu", json=corps, headers={"X-MANDATES-Token": JETON})
    assert r.status_code == 200 and r.json()["protection"] == "mandates" and JETON not in r.text


def _el(lignes=(("A", 10.0, 60.0), ("B", 5.0, 40.0)), protection=("mandates",)):
    return Q.construire(SAVED, {"asOf": "requete", "fonds": "requete"}, COLS, ["code"], [], resultat(lignes, protection), None, DEF)


def _erreurs(el):
    sortie = []
    Q.erreurs_liaison_query(el, sortie.append)
    return sortie


def _fonds(el):
    return [el["style"]["rowStyles"].get(r["rowKey"], {}).get("background") for r in el["content"]["rows"][1:]]


def test_protection_ecrite_puis_retiree_si_la_requete_ne_l_est_plus():
    el = _el()
    assert el["queryLink"]["protection"] == "mandates" and _erreurs(el) == []
    assert "protection" not in _el(protection=())["queryLink"]
    assert Q.actualiser_element(el, resultat([("A", 1.0, 100.0)]), None)["queryLink"]["protection"] == "mandates"
    assert "protection" not in Q.actualiser_element(el, resultat([("A", 1.0, 100.0)], protection=()), None)["queryLink"]


def test_formats_gsm():
    cs = _el()["style"]["columnStyles"]
    assert cs["c2"]["format"] == {"kind": "currency", "decimals": 0, "currency": "EUR"} and cs["c3"]["format"]["kind"] == "percent"


def test_bandes_par_rang_apres_changement_d_ordre():
    el = _el((("A", 3.0, 1.0), ("B", 2.0, 1.0), ("C", 1.0, 1.0)))
    el["queryLink"]["bandes"] = {"paire": "#E5CC92", "impaire": None}
    Q.poser_bandes(el)
    assert _fonds(el) == [None, "#E5CC92", None]
    a = el["content"]["rows"][1]["rowKey"]
    el["style"]["rowStyles"][a] = {"bold": True}                       # mise en forme propre au titre : elle le suit
    el = Q.actualiser_element(el, resultat([("C", 9.0, 1.0), ("A", 3.0, 1.0), ("B", 2.0, 1.0), ("D", 1.0, 1.0)]), None)
    assert _fonds(el) == [None, "#E5CC92", None, "#E5CC92"]
    assert el["style"]["rowStyles"][a] == {"bold": True, "background": "#E5CC92"} and _erreurs(el) == []
    assert el["style"]["rowStyles"]["r0"]["background"] == "#F2F2F2"  # l'en-tête n'est pas une bande


ABIMES = [lambda l: l.update(protection="autre"), lambda l: l.update(protection=None), lambda l: l.update(bandes={"paire": "#FFF", "impaire": None}),
          lambda l: l.update(bandes={"paire": "#FFFFFF"}), lambda l: l.update(bandes="#FFFFFF")]
SAINS = [lambda l: None, lambda l: l.pop("protection"), lambda l: l.update(bandes={"paire": "#e5cc92", "impaire": None})]


def test_ligne_total_vide_voulu_et_valeur_absente_gardee():
    """Bloc Total : les colonnes non sommées sont vides à dessein (""), pas « Non renseigné » ; une valeur absente ailleurs reste null."""
    df = {**DEF, "steps": DEF["steps"] + [{"type": "total", "cols": ["valorisation"], "labels": {"code": "Total"}}]}
    res = resultat([("A", 10.0, None), ("Total", 10.0, None)])
    el = Q.construire({**SAVED, "query": df}, {"asOf": "requete", "fonds": "requete"}, COLS, ["code"], [], res, None, df)
    poids = lambda e: [r["cells"]["c3"]["value"] for r in e["content"]["rows"][1:]]
    assert poids(el) == [None, ""] and _erreurs(el) == []
    apres = Q.actualiser_element(el, res, None)
    assert poids(apres) == [None, ""] and _erreurs(apres) == []
    sans = Q.actualiser_element(apres, res, None, DEF, apres["queryLink"]["source"])   # nouvelle version sans bloc Total
    assert poids(sans) == [None, None]


def test_module_de_session_seulement_derriere_le_portail(tmp_path):
    """Servi par GetGSMData à travers le portail : en accès direct la balise ferait un 404 à chaque ouverture."""
    from config import Settings
    from trame_api import creer_app
    c = TestClient(creer_app(Settings(data_dir=tmp_path, query_url="http://q")))
    pid = c.post("/api/projets", json={"nom": "Essai", "auteur": "Essai"}).json()["projectId"]
    balise = '<script src="/GetGSMData/static/js/session.js">'
    assert balise not in c.get(f"/projets/{pid}").text
    assert balise in c.get(f"/projets/{pid}", headers={"X-Proxy-Prefix": "/Trame"}).text


def _projet(el):
    from trame import projets
    p = projets.vierge("t")
    p["projectId"] = "prj-parite"
    p["slides"][0]["elements"] = [el]
    return p


def _node(script, *args):
    import shutil
    import subprocess
    from pathlib import Path
    node = shutil.which("node")
    if node is None:
        pytest.skip("node absent")
    racine = Path(__file__).resolve().parents[1]
    return json.loads(subprocess.run([node, str(racine / "tests" / script), str(racine), *map(str, args)],
                                     capture_output=True, text=True, timeout=60, check=True).stdout)


def test_parite_du_contrat(tmp_path):
    from trame import projets
    cas = []
    for abimer in SAINS + ABIMES:
        el = _el()
        abimer(el["queryLink"])
        cas.append(_projet(el))
    f = tmp_path / "cas.json"
    f.write_text(json.dumps(cas, ensure_ascii=False), encoding="utf-8")
    for i, (p, js) in enumerate(zip(cas, _node("query_contrat_parite.js", f))):
        py = [e for e in projets.erreurs(p) if "queryLink" in e]
        assert sorted(py) == sorted(js) and (i < len(SAINS)) == (py == []), (i, py, js)


def test_parite_des_bandes(tmp_path):
    el = _el((("A", 3.0, 1.0), ("B", 2.0, 1.0), ("C", 1.0, 1.0)))
    el["style"]["rowStyles"][el["content"]["rows"][1]["rowKey"]] = {"background": "#123456"}
    el["queryLink"]["bandes"] = {"paire": "#E5CC92", "impaire": None}
    f = tmp_path / "el.json"
    f.write_text(json.dumps(el, ensure_ascii=False), encoding="utf-8")
    js = _node("query_bandes.js", f)
    Q.poser_bandes(el)
    assert js == el
