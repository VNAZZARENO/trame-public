"""P10-18 correctif D12 — aucune formule ne disparaît lors d'une actualisation DataLoader suivie d'un tri automatique.

Vrai Workspace (moteur de formules test_calc_mode, faux DataLoader), vraies liaisons TRAME, lectures simulées à la frontière
/api/donnees/points. T1 (3 lignes, tri automatique décroissant sur C) : A libellé | B DataLoader | C = B·2 (référence qui suit
le tri) | D = SOMME($B$2:$B$4) (expression invariante, résultat qui change). T2 (non trié) : A DataLoader | B = A·3 | C = 1/(A-A)
(erreur). Chaque actualisation : toutes les formules présentes, expressions et résultats exacts, ordre, liaisons ; la suivante
prouve que les formules recalculent encore. Parcours : collective, validation individuelle, « Actualiser les données + recalculer ».
"""
import json
import os
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import expect

from test_calc_mode import trame  # noqa: F401
from test_phase5_sidebar_donnees import (  # noqa: F401
    attendre_resultats, cellule, enregistrer_et_lire, ouvrir, ouvrir_sidebar_clic_droit, relier_et_choisir, sidebar, tableau, valider,
)
from test_p10_d7_dataloader import MENU, SOUS, td

TICK = {"r2": "ZZF01 XX", "r3": "ZZF02 XX", "r4": "ZZF03 XX", "t2": "ZZF04 XX"}
NOM = {"r2": "CAC 40", "r3": "Nasdaq", "r4": "MSCI World"}
SEED = """async ([pid, ids]) => {
  const p = await (await fetch('api/projets/' + pid)).json(), els = p.slides[0].elements;
  const t1 = els.find(x => x.elementId === ids[0]), t2 = els.find(x => x.elementId === ids[1]);
  const lie = (e, cell, id, ticker, value) => { e.bindings.push({bindingId: id, role: 'cell', label: id, seriesId: 'fixture_fonds|' + ticker + '|NAV',
    universeId: 'fixture_fonds', dateRule: {kind: 'report'}, observation: {requested: '2026-08-31', observed: '2026-08-31'}}); cell.value = value; cell.bindingId = id; };
  const L = [['Indice', 'DataLoader', 'Formule', 'Somme'], ['CAC 40', 10, 'ZZF01 XX'], ['Nasdaq', 2, 'ZZF02 XX'], ['MSCI World', 5, 'ZZF03 XX']];
  t1.content.rows.forEach((r, i) => {
    r.cells.c1 = {value: L[i][0], bindingId: null};
    if (!i) { ['c2', 'c3', 'c4'].forEach((k, j) => { r.cells[k] = {value: L[0][j + 1], bindingId: null}; }); return; }
    r.cells.c2 = {value: null, bindingId: null}; lie(t1, r.cells.c2, 'b-' + r.rowKey, L[i][2], L[i][1]);
  });
  t1.style.columnStyles.c1 = {align: 'left', widthRatio: null, format: {kind: 'text', decimals: 0, currency: null}};
  t1.style.cellStyles = {r2: {c1: {bold: true}}};
  t2.content.rows[0].cells.c1 = {value: null, bindingId: null}; lie(t2, t2.content.rows[0].cells.c1, 'b-t2', 'ZZF04 XX', 7);
  const r = await fetch('api/projets/' + pid, {method: 'PUT', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
  if (!r.ok) throw new Error(await r.text());
}"""
SPY = """() => { const M = DeckMaker.calculationModel; if (!M.__espion) { const o = M.normalize; M.normalize = function () { window.__normalize++; return o.apply(this, arguments); }; M.__espion = true; } window.__normalize = 0; }"""
JOURS = ["2026-04-30", "2026-05-29", "2026-06-30", "2026-07-31", "2026-08-31"]


def base_vals():
    v = {d: {"ZZF01 XX": 10, "ZZF02 XX": 2, "ZZF03 XX": 5, "ZZF04 XX": 7} for d in JOURS}
    v["2026-07-31"] = {"ZZF01 XX": 9, "ZZF02 XX": 8, "ZZF03 XX": 1, "ZZF04 XX": 4}     # CAC immobile, Nasdaq / MSCI échangés
    v["2026-06-30"] = {"ZZF01 XX": 3, "ZZF02 XX": 6, "ZZF03 XX": 7, "ZZF04 XX": 2}     # MSCI, Nasdaq (immobile), CAC
    v["2026-05-29"] = {"ZZF01 XX": 1, "ZZF02 XX": 8, "ZZF03 XX": 9, "ZZF04 XX": 5}     # même classement : aucune permutation
    v["2026-04-30"] = {"ZZF01 XX": 20, "ZZF02 XX": 1, "ZZF03 XX": 2, "ZZF04 XX": 9}    # CAC, MSCI, Nasdaq
    return v


def preuve(page, nom, projet=None):
    if os.environ.get("TRAME_P10_PREUVES"):
        d = Path(os.environ["TRAME_P10_PREUVES"])
        (d / "captures").mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(d / "captures" / f"{nom}.png"), animations="disabled")
        if projet is not None:
            (d / "etats").mkdir(parents=True, exist_ok=True)
            (d / "etats" / f"{nom}.json").write_text(json.dumps(projet["slides"], ensure_ascii=False, indent=1), encoding="utf-8")


def preparer(ouvrir, vals):
    page, pid, ids = ouvrir([{"nom": "Indices", "lignes": 4, "colonnes": 4}, {"nom": "Autre", "lignes": 1, "colonnes": 3}])

    def points(route):
        serie = parse_qs(urlparse(route.request.url).query).get("serie", [""])[0]
        t = serie.split("|")[1] if serie.count("|") == 2 else ""
        if t not in TICK.values():
            return route.continue_()
        return route.fulfill(status=200, content_type="application/json",
                             body=json.dumps({"points": [{"date": d, "value": vals[d][t]} for d in sorted(vals)]}))

    page.route("**/api/donnees/points?*", points)
    page.evaluate(SEED, [pid, ids])
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{ids[0]}'] td[data-dm-row='r4']")
    if page.locator("[data-ref=btnDetect]").get_attribute("aria-checked") == "true":
        page.locator("[data-ref=btnDetect]").click()
    t1, t2 = ids
    for i, rk in ((2, "r2"), (3, "r3"), (4, "r4")):                     # formules saisies au clavier
        for ck, expr in (("c3", f"=B{i}*2"), ("c4", "=SOMME($B$2:$B$4)")):
            td(page, t1, rk, ck).click(); page.keyboard.type(expr); page.keyboard.press("Enter")
    for ck, expr in (("c2", "=A1*3"), ("c3", "=1/(A1-A1)")):
        td(page, t2, "r1", ck).click(); page.keyboard.type(expr); page.keyboard.press("Enter")
    regler(page, t1, "r2", "c3", "1re ligne = en-tête (fixe)", "menuitemcheckbox")
    regler(page, t1, "r2", "c3", "Décroissant", "menuitemradio")
    return page, pid, t1, t2


def regler(page, eid, rk, ck, libelle, role):
    page.keyboard.press("Escape")
    c = td(page, eid, rk, ck); c.click(); c.click(button="right")
    expect(page.locator(MENU)).to_be_visible()
    page.locator(MENU).get_by_role("menuitem", name="Trier", exact=True).hover()
    page.locator(SOUS).get_by_role(role, name=re.compile("^" + re.escape(libelle))).click()


def actualiser(page, eid, date):
    """Actualisation collective réelle ; renvoie le nombre d'appels à calculationModel.normalize. Réunification V115 :
    étape Dates P10-26 (« Actualiser les données liées », règle « report » lue à l'ancre Paris fixée à `date`)."""
    page.evaluate("d => { window.TRAME_PARIS_TODAY = d; }", date)
    ouvrir_sidebar_clic_droit(page, eid)
    sidebar(page).locator("[data-act=refresh]").click()
    page.wait_for_selector(".dm-tdp[data-step=dates]")
    expect(sidebar(page).locator("[data-act=apply]")).to_be_enabled()
    attendre_resultats(page)
    page.evaluate(SPY)
    sidebar(page).locator("[data-act=apply]").click()
    page.wait_for_selector(".dm-tdp[data-step=grid]")
    return page.evaluate("window.__normalize")


def verifier(p, t1, t2, vals, date, ordre, date_t2=None):
    """Toutes les formules présentes, expressions et résultats exacts, ordre et liaisons ; renvoie un résumé lisible."""
    v = vals[date]
    t = tableau(p, t1)
    b = {x["bindingId"]: x for x in t["bindings"]}
    lignes = t["content"]["rows"][1:]
    assert [r["rowKey"] for r in lignes] == ordre, [r["rowKey"] for r in lignes]
    somme = sum(v[TICK[rk]] for rk in ("r2", "r3", "r4"))
    for i, r in enumerate(lignes, start=2):
        c = r["cells"]
        assert c["c1"]["value"] == NOM[r["rowKey"]] and c["c2"]["value"] == v[TICK[r["rowKey"]]]
        assert b[c["c2"]["bindingId"]]["seriesId"] == f"fixture_fonds|{TICK[r['rowKey']]}|NAV" and c["c2"]["bindingId"] == "b-" + r["rowKey"]
        assert "formula" in c["c3"] and "formula" in c["c4"], (r["rowKey"], c)        # D12 : aucune formule supprimée
        assert c["c3"]["formula"]["expr"] == f"=B{i}*2" and c["c3"]["value"] == 2 * v[TICK[r["rowKey"]]]
        assert c["c4"]["formula"]["expr"] == "=SOMME($B$2:$B$4)" and c["c4"]["value"] == somme
    assert t["style"]["cellStyles"]["r2"]["c1"]["bold"] is True
    u = tableau(p, t2)["content"]["rows"][0]["cells"]
    w = vals[date_t2 or date]   # V115 : « Actualiser les données liées » (P10-26) relit le seul tableau actualisé ; l'autre garde sa lecture
    assert u["c1"]["value"] == w["ZZF04 XX"] and u["c1"]["bindingId"] == "b-t2"
    assert "formula" in u["c2"] and u["c2"]["formula"]["expr"] == "=A1*3" and u["c2"]["value"] == 3 * w["ZZF04 XX"], u
    assert "formula" in u["c3"] and u["c3"]["formula"]["expr"] == "=1/(A1-A1)" and u["c3"]["formula"]["state"] == "error", u
    return [r["rowKey"] for r in lignes]


def test_d12_collective_formules_conservees_actualisations_successives(ouvrir):  # noqa: F811
    vals = base_vals()
    page, pid, t1, t2 = preparer(ouvrir, vals)
    p = enregistrer_et_lire(page, pid)
    verifier(p, t1, t2, vals, "2026-08-31", ["r2", "r4", "r3"], date_t2="2026-08-31")         # CAC 20, MSCI 10, Nasdaq 4
    n = actualiser(page, t1, "2026-07-31")                               # CAC immobile, Nasdaq / MSCI échangés
    p = enregistrer_et_lire(page, pid)
    preuve(page, "P10-18_D12_1_collective_ligne_immobile", p)
    verifier(p, t1, t2, vals, "2026-07-31", ["r2", "r3", "r4"], date_t2="2026-08-31")
    assert n == 2, n                                                     # permutation : second recalcul
    page.locator("[data-ref=btnUndo]").click()                          # une seule opération
    verifier(enregistrer_et_lire(page, pid), t1, t2, vals, "2026-08-31", ["r2", "r4", "r3"], date_t2="2026-08-31")
    page.locator("[data-ref=btnRedo]").click()
    verifier(enregistrer_et_lire(page, pid), t1, t2, vals, "2026-07-31", ["r2", "r3", "r4"], date_t2="2026-08-31")
    actualiser(page, t1, "2026-06-30")                                   # MSCI, Nasdaq (immobile), CAC
    verifier(enregistrer_et_lire(page, pid), t1, t2, vals, "2026-06-30", ["r4", "r3", "r2"], date_t2="2026-08-31")
    n = actualiser(page, t1, "2026-05-29")                               # classement inchangé : aucun second recalcul
    p = enregistrer_et_lire(page, pid)
    verifier(p, t1, t2, vals, "2026-05-29", ["r4", "r3", "r2"], date_t2="2026-08-31")
    assert n == 1, n
    page.reload()                                                        # F5 puis nouvelle actualisation
    page.wait_for_selector(f"[data-dm-element-id='{t1}'] td[data-dm-row='r4']")
    actualiser(page, t1, "2026-04-30")
    p = enregistrer_et_lire(page, pid)
    preuve(page, "P10-18_D12_2_apres_F5_actualisation", p)
    verifier(p, t1, t2, vals, "2026-04-30", ["r2", "r4", "r3"], date_t2="2026-08-31")
    exporter_d12(p)
    # protection historique : une valeur saisie volontairement à la place d'une formule la remplace toujours
    td(page, t1, "r3", "c4").click(); page.keyboard.type("5"); page.keyboard.press("Enter")
    c = next(r for r in tableau(enregistrer_et_lire(page, pid), t1)["content"]["rows"] if r["rowKey"] == "r3")["cells"]["c4"]
    assert "formula" not in c and c["value"] == 5, c


def exporter_d12(p):
    """Export PowerPoint natif (moteur d'export inchangé) : PowerPoint reçoit les RÉSULTATS des formules TRAME, pas un moteur de
    calcul. Ordre trié, valeurs recalculées, aucune métadonnée interne."""
    import io
    import tempfile
    import zipfile
    from fastapi.testclient import TestClient
    from pptx import Presentation
    from config import Settings
    from trame import projets
    from trame_api import creer_app
    with tempfile.TemporaryDirectory() as tmp:
        r = Settings(data_dir=Path(tmp) / "data", dataloader_url="http://127.0.0.1:9/api", export_pdf=False, export_pptx=True)
        (r.data_dir / "images").mkdir(parents=True)
        cree = projets.creer(r, p, "D12")
        rep = TestClient(creer_app(r)).post(f"/api/projets/{cree['projectId']}/export.pptx",
                                            json={"revision": cree["trame"]["revision"], "confirmations": ["origine-indisponible"]})
        assert rep.status_code == 200, rep.text
        octets = rep.content
    tables = [sh.table for sh in Presentation(io.BytesIO(octets)).slides[0].shapes if sh.has_table]
    t = next(x for x in tables if x.cell(0, 0).text == "Indice")
    norm = lambda s: re.sub(r"[\s,]00$", "", s)  # noqa: E731
    assert [[norm(t.cell(i, j).text) for j in range(4)] for i in range(1, 4)] == [
        ["CAC 40", "20", "40", "23"], ["MSCI World", "2", "4", "23"], ["Nasdaq", "1", "2", "23"]]
    xml = b"".join(zipfile.ZipFile(io.BytesIO(octets)).read(n) for n in zipfile.ZipFile(io.BytesIO(octets)).namelist() if n.endswith(".xml"))
    assert b"originalOrder" not in xml and b"headerRows" not in xml and b"fixture_fonds" not in xml and b"SOMME" not in xml
    if os.environ.get("TRAME_P10_PREUVES"):
        Path(os.environ["TRAME_P10_PREUVES"], "P10-18_D12_formules_triees.pptx").write_bytes(octets)


def test_d12_validation_individuelle_sidebar(ouvrir):  # noqa: F811
    vals = base_vals()
    vals["2026-07-31"]["ZZF01 XX"] = 3                                   # CAC seul : C 6 → MSCI, CAC, Nasdaq (immobile)
    page, pid, t1, t2 = preparer(ouvrir, vals)
    ouvrir_sidebar_clic_droit(page, t1)
    cellule(page, "L2C2").click()                                        # CAC 40 (1re ligne de données)
    relier_et_choisir(page, "ZZF01 XX", "1m")
    page.evaluate(SPY)
    valider(page)
    n = page.evaluate("window.__normalize")
    p = enregistrer_et_lire(page, pid)
    preuve(page, "P10-18_D12_3_validation_individuelle", p)
    t = tableau(p, t1)
    lignes = t["content"]["rows"][1:]
    assert [r["rowKey"] for r in lignes] == ["r4", "r2", "r3"] and n == 2, ([r["rowKey"] for r in lignes], n)
    attendus = {"r4": 5, "r2": 3, "r3": 2}
    for i, r in enumerate(lignes, start=2):
        c = r["cells"]
        assert "formula" in c["c3"] and "formula" in c["c4"], (r["rowKey"], c)
        assert c["c2"]["value"] == attendus[r["rowKey"]] and c["c3"]["formula"]["expr"] == f"=B{i}*2" and c["c3"]["value"] == 2 * attendus[r["rowKey"]]
        assert c["c4"]["formula"]["expr"] == "=SOMME($B$2:$B$4)" and c["c4"]["value"] == 10
    u = tableau(p, t2)["content"]["rows"][0]["cells"]
    assert "formula" in u["c2"] and u["c2"]["value"] == 21 and "formula" in u["c3"]
    actualiser(page, t1, "2026-06-30")                                   # recalcul futur : les formules vivent encore
    p = enregistrer_et_lire(page, pid)
    t = tableau(p, t1)
    assert all("formula" in r["cells"]["c3"] and "formula" in r["cells"]["c4"] for r in t["content"]["rows"][1:])
    # CAC (règle « 1 mois avant » → observation du 29/05 : 1) + Nasdaq 6 + MSCI 7 au 30/06 = 14, recalculé par les formules
    assert [r["cells"]["c4"]["value"] for r in t["content"]["rows"][1:]] == [14, 14, 14]


def test_d12_actualiser_les_donnees_et_recalculer(ouvrir):  # noqa: F811
    vals = base_vals()
    page, pid, t1, t2 = preparer(ouvrir, vals)
    enregistrer_et_lire(page, pid)
    vals["2026-08-31"] = dict(vals["2026-07-31"])                        # même date, nouvelles valeurs de la source
    page.evaluate(SPY)
    page.locator("[data-ref=btnRecalculate]").click()
    page.get_by_role("menuitem", name="Actualiser les données + recalculer", exact=True).click()
    expect(page.locator("[data-ref=calculationStatus]")).to_have_attribute("data-state", "unavailable")   # calcul terminé ; la formule d'erreur volontaire (T2) le signale
    p = enregistrer_et_lire(page, pid)
    preuve(page, "P10-18_D12_4_actualiser_et_recalculer", p)
    verifier(p, t1, t2, vals, "2026-08-31", ["r2", "r3", "r4"])
    vals["2026-08-31"] = dict(vals["2026-06-30"])                        # recalcul futur sur les mêmes formules
    page.locator("[data-ref=btnRecalculate]").click()
    page.get_by_role("menuitem", name="Actualiser les données + recalculer", exact=True).click()
    expect(page.locator("[data-ref=calculationStatus]")).to_have_attribute("data-state", "unavailable")   # calcul terminé ; la formule d'erreur volontaire (T2) le signale
    verifier(enregistrer_et_lire(page, pid), t1, t2, vals, "2026-08-31", ["r4", "r3", "r2"])
