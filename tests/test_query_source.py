"""Objets Query (lot 1) : contrat queryLink, paramètres, formats, construction, actualisation par clé, client Query.

Sans réseau : Query est simulé par un transport httpx. Résultats réels enregistrés au lot 0 (Top 5 FUND_A au 30/11 et au
31/10/2026, recoupés avec le serveur MCP) dans tests/fixtures/query/.
"""
import copy
import json
import threading
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from trame import projets
from trame import query_source as Q

FX = Path(__file__).parent / "fixtures" / "query"
NOV = json.loads((FX / "top5_peq_2026-11-30.json").read_text(encoding="utf-8"))
OCT = json.loads((FX / "top5_peq_2026-10-31.json").read_text(encoding="utf-8"))
DEF = json.loads((FX / "definition_top5.json").read_text(encoding="utf-8"))
SAVED = {"id": DEF["id"], "name": "Top 5 des positions par fonds", "groupe": "Reunion de Gestion", "query": DEF["query"]}
COLS = [{"col": "rang", "header": "Rang"}, {"col": "nom", "header": "Titre"}, {"col": "pays", "header": "Pays"},
        {"col": "valeur_eur", "header": "Valeur"}, {"col": "poids", "header": "Poids"}]
TITRE_A, TITRE_B = "XX0000000204", "XX0000000207"


def _el(res=NOV, libres=("Commentaire",)):
    return Q.construire(SAVED, {"asOf": "2026-11-30", "fonds": ["FUND_A"]}, COLS, ["isin"], list(libres), res, "2026-11-30", DEF["query"])


def _erreurs(el):
    p = projets.vierge("t")
    p["slides"][0]["elements"] = [el]
    return projets.erreurs(p)


def _valeurs(el, col):
    k = next(c["columnKey"] for c in el["content"]["columns"] if c["header"] == col)
    return [r["cells"][k]["value"] for r in el["content"]["rows"][1:]]


def _ecrire(el, isin, texte):
    rk = dict(el["queryLink"]["mapping"]["rows"])[isin]
    k = el["queryLink"]["free"]["columns"][0]
    next(r for r in el["content"]["rows"] if r["rowKey"] == rk)["cells"][k]["value"] = texte


# ── construction ─────────────────────────────────────────────────────────────────────────────────────────────────────

def test_tableau_construit_valide_et_formats():
    el = _el()
    assert _erreurs(el) == []
    assert [c["header"] for c in el["content"]["columns"]] == ["Rang", "Titre", "Pays", "Valeur", "Poids", "Commentaire"]
    f = {c["header"]: el["style"]["columnStyles"][c["columnKey"]]["format"] for c in el["content"]["columns"]}
    assert f["Poids"] == {"kind": "percent", "decimals": 2, "currency": None}       # points de % : JAMAIS percentBasis fraction
    assert f["Valeur"]["kind"] == "currency" and f["Valeur"]["currency"] == "EUR" and f["Rang"]["decimals"] == 0
    assert _valeurs(el, "Poids") == [7.450041, 4.17176, 3.310084, 3.307524, 2.683783]
    lien = el["queryLink"]
    assert lien["automationId"].startswith("aql-") and lien["source"]["revision"] == Q.empreinte(DEF["query"])
    assert lien["lastRefresh"]["status"] == "ok" and lien["lastRefresh"]["served"] == {"": "2026-11-30"}
    assert [k for k, _ in lien["mapping"]["rows"]][:2] == [TITRE_A, TITRE_B]


def test_format_date_et_revision_comme_query():
    assert Q.format_defaut("date", "str", ["2026-11-30", None])["kind"] == "date"
    assert Q.format_defaut("nom", "str", ["Société fictive 42"])["kind"] == "text"
    assert Q.format_defaut("perf_ytd", "float", [1.0])["kind"] == "percent"
    # même empreinte que Query : sha256 du JSON canonique sans le nom
    assert Q.empreinte({**DEF["query"], "name": "autre nom"}) == Q.empreinte(DEF["query"])


@pytest.mark.parametrize("cols,cle,message", [
    ([{"col": "inconnue"}], ["isin"], "absentes"),
    (COLS, ["fonds"], "répétée"),
    (COLS, ["absente"], "clé absente"),
    ([], ["isin"], "colonnes au total"),
])
def test_construction_refusee(cols, cle, message):
    with pytest.raises(Q.QueryRefus, match=message):
        Q.construire(SAVED, {"asOf": "requete", "fonds": "requete"}, cols, cle, [], NOV, None, DEF["query"])


def test_trop_de_lignes_refuse():
    gros = copy.deepcopy(NOV)
    gros["n_rows"] = Q.LIGNES_MAX + 1
    with pytest.raises(Q.QueryRefus, match="au plus sur une slide"):
        Q.construire(SAVED, {"asOf": "requete", "fonds": "requete"}, COLS, ["isin"], [], gros, None, DEF["query"])


# ── actualisation par clé ────────────────────────────────────────────────────────────────────────────────────────────

def test_actualisation_saisies_suivent_la_cle_et_orphelines():
    el = _el()
    _ecrire(el, TITRE_A, "Renforcé")
    _ecrire(el, TITRE_B, "Allégé")
    rk_aix = dict(el["queryLink"]["mapping"]["rows"])[TITRE_A]
    el["style"]["rowStyles"][rk_aix] = {"bold": True}
    rk_soi = dict(el["queryLink"]["mapping"]["rows"])[TITRE_B]
    el["style"]["rowStyles"][rk_soi] = {"bold": True}
    oct_ = Q.actualiser_element(el, OCT, "2026-10-31", aujourd_hui="2026-12-09")
    assert _erreurs(oct_) == []
    assert _valeurs(oct_, "Titre")[2] == "Société fictive 06" and _valeurs(oct_, "Commentaire")[2] == "Renforcé"   # 1er → 3e, saisie suivie
    assert dict(oct_["queryLink"]["mapping"]["rows"])[TITRE_A] == rk_aix and oct_["style"]["rowStyles"][rk_aix] == {"bold": True}
    assert rk_soi not in oct_["style"]["rowStyles"]                                     # ligne sortie : style retiré
    orph = oct_["queryLink"]["free"]["orphans"]
    assert [(o["key"], o["label"], o["since"]) for o in orph] == [(TITRE_B, "Société fictive 42", "2026-12-09")]
    assert _valeurs(oct_, "Commentaire").count("Allégé") == 0
    # retour en novembre : Société fictive 42 revient, sa saisie aussi ; l'orpheline disparaît
    nov = Q.actualiser_element(oct_, NOV, "2026-11-30")
    assert _valeurs(nov, "Commentaire")[:2] == ["Renforcé", "Allégé"] and nov["queryLink"]["free"]["orphans"] == []
    assert nov["content"]["rows"][0] == el["content"]["rows"][0]                          # en-tête intact (renommages gardés)


def test_actualisation_refuse_une_colonne_disparue_sans_rien_changer():
    el = _el()
    sans_poids = copy.deepcopy(NOV)
    i = [c["name"] for c in sans_poids["columns"]].index("poids")
    sans_poids["columns"].pop(i)
    for r in sans_poids["rows"]:
        r.pop(i)
    avant = copy.deepcopy(el)
    with pytest.raises(Q.QueryRefus, match="colonne disparue.*poids"):
        Q.actualiser_element(el, sans_poids, "2026-11-30")
    assert el == avant


def test_avertissements_glissement_tolere_retard_signale():
    week_end = {**OCT, "warnings": ["positions : demandé 2026-10-31, servi 2026-10-30"]}
    assert Q._avertissements(week_end, "2026-10-31")[1:] == ([], "ok")
    retard = {**NOV, "provenance": [{"scope": "FUND_I", "served_date": "2026-11-20"}], "warnings": []}
    servies, avert, statut = Q._avertissements(retard, "2026-11-30")
    assert statut == "warning" and "FUND_I servi au 20/11/2026" in avert[0]
    omis = {**NOV, "warnings": ["fonds FUND_H omis : aucune donnée"]}
    assert Q._avertissements(omis, "2026-11-30")[2] == "warning"


# ── paramètres ───────────────────────────────────────────────────────────────────────────────────────────────────────

def test_parametres_fonds_et_date():
    d, req = Q.parametrer(DEF["query"], {"asOf": "presentation", "fonds": "presentation"}, "2026-12-08", "FUND_A")
    assert d["as_of"] == "2026-12-08" and d["fonds"] == ["FUND_A"] and req == "2026-12-08"
    assert DEF["query"]["fonds"] == "tous"                                              # copie : la définition figée ne bouge pas
    d, req = Q.parametrer(DEF["query"], {"asOf": "requete", "fonds": "requete"}, "2026-12-08", None)
    assert d["as_of"] == "latest" and d["fonds"] == "tous" and req is None
    d, _ = Q.parametrer(DEF["query"], {"asOf": "2026-11-30", "fonds": ["FUND_A", "FUND_B"]}, "2026-12-08", None)
    assert d["as_of"] == "2026-11-30" and d["fonds"] == ["FUND_A", "FUND_B"]
    with pytest.raises(Q.QueryRefus, match="pas de fonds"):
        Q.parametrer(DEF["query"], {"asOf": "presentation", "fonds": "presentation"}, "2026-12-08", None)
    with pytest.raises(Q.QueryRefus):
        Q.valider_params({"asOf": "hier", "fonds": "requete"})
    assert Q.valider_params({"fonds": ["FUND_A"]}) == {"asOf": "presentation", "fonds": ["FUND_A"]}


# ── contrat ──────────────────────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("abimer,attendu", [
    (lambda el: el.update(excelLink={"automationId": "axl-1"}), "Excel"),
    (lambda el: el["bindings"].append({"bindingId": "b1", "role": "series", "seriesId": "u|t|c", "universeId": "u"}), "DataLoader"),
    (lambda el: el["queryLink"]["free"]["columns"].append("c1"), "free.columns"),
    (lambda el: el["queryLink"]["free"].update(columns=[]), "soit reliée à Query"),
    (lambda el: el["queryLink"]["source"].update(revision="x"), "source.revision"),
    (lambda el: el["queryLink"].update(automationId="axl-1"), "automationId"),
    (lambda el: el["queryLink"]["mapping"]["rows"].append(["X", "inconnue"]), "mapping.rows"),
    (lambda el: el["queryLink"]["params"].update(fonds=["fund_a"]), "params.fonds"),
    (lambda el: el["queryLink"].update(kind="chart"), "kind"),
    (lambda el: el["queryLink"].update(inconnue=1), "attendu"),
])
def test_contrat_refuse(abimer, attendu):
    el = _el()
    abimer(el)
    assert any(attendu in e for e in _erreurs(el)), _erreurs(el)


def test_copie_renouvelle_l_identite_d_automatisation():
    p = projets.vierge("t")
    el = _el()
    p["slides"][0]["elements"] = [el]
    c = projets.copie(p)
    lien = c["slides"][0]["elements"][0]["queryLink"]
    assert lien["automationId"] != el["queryLink"]["automationId"] and lien["definition"] == el["queryLink"]["definition"]
    assert projets.erreurs(c) == []


def test_deux_objets_ne_partagent_pas_une_automatisation():
    p = projets.vierge("t")
    a, b = _el(), _el()
    b["queryLink"]["automationId"] = a["queryLink"]["automationId"]
    p["slides"][0]["elements"] = [a, b]
    assert any("automation" in e and "dupliqu" in e.lower() or "aql" in e for e in projets.erreurs(p)), projets.erreurs(p)


# ── client Query simulé ──────────────────────────────────────────────────────────────────────────────────────────────

class FauxQuery:
    def __init__(self, resultat=NOV, statut="done", expire_une_fois=False, panne=False):
        self.resultat, self.statut, self.panne, self.expire = resultat, statut, panne, expire_une_fois
        self.runs, self.envois = 0, []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        if self.panne:
            raise httpx.ConnectError("refusé", request=req)
        p = req.url.path
        if p == "/api/run":
            self.runs += 1
            self.envois.append(json.loads(req.content))
            return httpx.Response(202, json={"job_id": f"j{self.runs}"})
        if p.startswith("/api/jobs/") and p.endswith("/data"):
            if self.expire:
                self.expire = False
                return httpx.Response(404, json={"detail": "Résultat expiré : relancez l'exécution."})
            return httpx.Response(200, json=self.resultat)
        if p.startswith("/api/jobs/"):
            return httpx.Response(200, json={"status": self.statut, "error": "source en panne" if self.statut == "error" else None, "elapsed_s": 0.1})
        if p == f"/api/saved/{SAVED['id']}":
            return httpx.Response(200, json=SAVED)
        if p == "/api/revisions":
            return httpx.Response(200, json={"requetes": {SAVED["id"]: {"revision": "r"}}, "graphiques": {}})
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


def test_import_puis_actualisation_par_le_client(query):
    el = Q.nouveau_tableau(REG, {"requeteId": SAVED["id"], "params": {"asOf": "2026-11-30", "fonds": "presentation"},
                                 "colonnes": COLS, "cle": ["isin"], "libres": ["Commentaire"], "contexte": CTX})
    assert query.envois[0]["fonds"] == ["FUND_A"] and query.envois[0]["as_of"] == "2026-11-30"
    assert _erreurs(el) == []
    r = Q.actualiser(REG, el, CTX)                       # même définition, même date : servie par la mémoire
    assert r["fromCache"] and query.runs == 1
    query.resultat = OCT
    r = Q.actualiser(REG, el, CTX, forcer=True)
    assert query.runs == 2 and _valeurs(r["element"], "Titre")[0] == "Société fictive 36"


def test_une_seule_lecture_en_vol(query, monkeypatch):
    lent = threading.Event()
    vrai = Q._executer_job

    def job(reglages, definition):
        lent.wait(2)
        return vrai(reglages, definition)
    monkeypatch.setattr(Q, "_executer_job", job)
    sorties = []
    fils = [threading.Thread(target=lambda: sorties.append(Q.executer(REG, {"steps": [1], "as_of": "2026-11-30"}))) for _ in range(4)]
    for f in fils:
        f.start()
    lent.set()
    for f in fils:
        f.join(5)
    assert query.runs == 1 and len(sorties) == 4


def test_job_expire_rejoue_une_fois_et_erreurs(query):
    query.expire = True
    assert Q.executer(REG, {"steps": [1]})["n_rows"] == 5 and query.runs == 2
    Q.vider_memoire()
    query.statut = "error"
    with pytest.raises(Q.QueryRefus, match="source en panne"):
        Q.executer(REG, {"steps": [2]})
    query.panne = True
    with pytest.raises(Q.QueryIndisponible):
        Q.executer(REG, {"steps": [3]})


def test_liaison_coupee():
    with pytest.raises(Q.QueryIndisponible, match="coupée"):
        Q.banque(SimpleNamespace(query_url=""))


# ── parité avec contrats.js › validateQueryLink ──────────────────────────────────────────────────────────────────────

def test_parite_du_contrat_avec_le_navigateur(tmp_path):
    import shutil
    import subprocess
    node = shutil.which("node")
    if node is None:
        pytest.skip("node absent")
    abimages = [lambda el: None,
                lambda el: el.update(excelLink={"automationId": "axl-1"}),
                lambda el: el["queryLink"]["free"]["columns"].append("c1"),
                lambda el: el["queryLink"]["free"].update(columns=[]),
                lambda el: el["queryLink"]["source"].update(revision="x"),
                lambda el: el["queryLink"].update(automationId="axl-1"),
                lambda el: el["queryLink"]["mapping"]["rows"].append(["X", "inconnue"]),
                lambda el: el["queryLink"]["params"].update(fonds=["fund_a"]),
                lambda el: el["queryLink"]["params"].update(asOf="2026-02-30"),
                lambda el: el["queryLink"].update(kind="chart"),
                lambda el: el["queryLink"]["mapping"].update(key=[]),
                lambda el: el["queryLink"]["mapping"].update(headerRow="zz"),
                lambda el: el["queryLink"]["free"]["orphans"].append({"key": "K", "label": "L", "cells": {"c6": {"value": [1]}}, "since": "2026-12-09"}),
                lambda el: el["queryLink"]["lastRefresh"].update(status="bof"),
                lambda el: el["queryLink"].update(definition={"steps": []}),
                lambda el: el["queryLink"].update(inconnue=1)]
    projets_cas = []
    for abimer in abimages:
        p = projets.vierge("t")
        p["projectId"] = "prj-parite"
        el = _el()
        abimer(el)
        p["slides"][0]["elements"] = [el]
        projets_cas.append(p)
    f = tmp_path / "cas.json"
    f.write_text(json.dumps(projets_cas, ensure_ascii=False), encoding="utf-8")
    racine = Path(__file__).resolve().parents[1]
    sortie = subprocess.run([node, str(racine / "tests" / "query_contrat_parite.js"), str(racine), str(f)],
                            capture_output=True, text=True, timeout=60, check=True).stdout
    js = json.loads(sortie)
    for i, p in enumerate(projets_cas):
        py = [e for e in projets.erreurs(p) if "queryLink" in e]
        assert sorted(py) == sorted(js[i]), (i, py, js[i])
        assert (i == 0) == (py == []), (i, py)


def test_verrou_du_navigateur(tmp_path):
    import shutil
    import subprocess
    node = shutil.which("node")
    if node is None:
        pytest.skip("node absent")
    p = projets.vierge("t")
    p["slides"][0]["elements"] = [_el()]
    f = tmp_path / "p.json"
    f.write_text(json.dumps(p, ensure_ascii=False), encoding="utf-8")
    racine = Path(__file__).resolve().parents[1]
    r = json.loads(subprocess.run([node, str(racine / "tests" / "query_verrou.js"), str(racine), str(f)],
                                  capture_output=True, text=True, timeout=60, check=True).stdout)
    assert r.pop("collect") == 1
    autorises = {"saisieLibre", "enTete", "tri", "style", "objetSupprime"}
    for geste, msg in r.items():
        assert (msg is None) == (geste in autorises), (geste, msg)
    assert "fenêtre Query" in r["liaisonModifiee"] and "viennent de la requête" in r["valeurReliee"]
