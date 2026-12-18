"""P10-18 correctif D9 — le tri automatique d'un tableau DataLoader se fait sur les résultats de formules RECALCULÉS.

Vrai Workspace avec moteur de formules (test_calc_mode) et faux DataLoader ; vraies liaisons TRAME (role cell, seriesId,
règle « report ») ; lectures simulées à la frontière /api/donnees/points. Tableau : Indice | DataLoader | Formule (=B*2) |
Indirect (=C+1). Parcours : actualisation collective (date du reporting), validation individuelle de la sidebar,
« Actualiser les données + recalculer ». Le test vérifie l'ORDRE réel des lignes après recalcul, pas seulement les valeurs.
"""
import json
import os
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import expect

from test_calc_mode import trame  # noqa: F401
from test_phase5_sidebar_donnees import (  # noqa: F401
    cellule, enregistrer_et_lire, ouvrir, ouvrir_sidebar_clic_droit, relier_et_choisir, sidebar, tableau, valider,
)
from test_p10_d7_dataloader import MENU, SOUS, actualiser, td

TICK = {"r2": "ZZF01 XX", "r3": "ZZF02 XX"}
SEED = """async ([pid, eid]) => {
  const p = await (await fetch('api/projets/' + pid)).json(), e = p.slides[0].elements.find(x => x.elementId === eid);
  const L = [['Indice', 'DataLoader', 'Formule', 'Indirect'], ['CAC 40', 10, 'ZZF01 XX'], ['Nasdaq', 2, 'ZZF02 XX']];
  e.content.rows.forEach((r, i) => {
    r.cells.c1 = {value: L[i][0], bindingId: null};
    if (!i) { ['c2', 'c3', 'c4'].forEach((k, j) => { r.cells[k] = {value: L[0][j + 1], bindingId: null}; }); return; }
    const bindingId = 'b-' + r.rowKey;
    e.bindings.push({bindingId, role: 'cell', label: L[i][0], seriesId: 'fixture_fonds|' + L[i][2] + '|NAV', universeId: 'fixture_fonds',
      dateRule: {kind: 'report'}, observation: {requested: '2026-08-31', observed: '2026-08-31'}});
    r.cells.c2 = {value: L[i][1], bindingId};
  });
  e.style.columnStyles.c1 = {align: 'left', widthRatio: null, format: {kind: 'text', decimals: 0, currency: null}};
  e.style.cellStyles = {r2: {c1: {bold: true}}};
  const r = await fetch('api/projets/' + pid, {method: 'PUT', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
  if (!r.ok) throw new Error(await r.text());
}"""


def preuve(page, nom):
    if os.environ.get("TRAME_P10_PREUVES"):
        d = Path(os.environ["TRAME_P10_PREUVES"]) / "captures"
        d.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(d / f"{nom}.png"), animations="disabled")


def preparer(ouvrir, vals):
    page, pid, ids = ouvrir([{"nom": "Indices", "lignes": 3, "colonnes": 4}])
    eid = ids[0]

    def points(route):
        serie = parse_qs(urlparse(route.request.url).query).get("serie", [""])[0]
        t = serie.split("|")[1] if serie.count("|") == 2 else ""
        if t not in TICK.values():
            return route.continue_()
        return route.fulfill(status=200, content_type="application/json",
                             body=json.dumps({"points": [{"date": d, "value": vals[d][t]} for d in sorted(vals)]}))

    page.route("**/api/donnees/points?*", points)
    page.evaluate(SEED, [pid, eid])
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{eid}'] td[data-dm-row='r3']")
    if page.locator("[data-ref=btnDetect]").get_attribute("aria-checked") == "true":
        page.locator("[data-ref=btnDetect]").click()
    for rk, ligne in (("r2", 2), ("r3", 3)):                     # formules saisies au clavier (C = 2 B, D = C + 1)
        for ck, expr in (("c3", f"=B{ligne}*2"), ("c4", f"=C{ligne}+1")):
            td(page, eid, rk, ck).click(); page.keyboard.type(expr); page.keyboard.press("Enter")
    return page, pid, eid


def regler(page, eid, rk, ck, libelle, role):
    page.keyboard.press("Escape")
    c = td(page, eid, rk, ck); c.click(); c.click(button="right")
    expect(page.locator(MENU)).to_be_visible()
    page.locator(MENU).get_by_role("menuitem", name="Trier", exact=True).hover()
    page.locator(SOUS).get_by_role(role, name=re.compile("^" + re.escape(libelle))).click()


def etat(p, eid):
    """[(rowKey, B, C, D, exprC, exprD, bindingId, seriesId)] des lignes de données dans l'ordre affiché."""
    t = tableau(p, eid)
    b = {x["bindingId"]: x for x in t["bindings"]}
    return [(r["rowKey"], r["cells"]["c2"]["value"], r["cells"]["c3"]["value"], r["cells"]["c4"]["value"],
             r["cells"]["c3"]["formula"]["expr"], r["cells"]["c4"]["formula"]["expr"], r["cells"]["c2"]["bindingId"],
             b[r["cells"]["c2"]["bindingId"]]["seriesId"]) for r in t["content"]["rows"][1:]]


def attendu(vals, date, ordre):
    """Ordre des rowKey + valeurs recalculées ; les formules désignent la ligne affichée (positions 2 et 3)."""
    return [(rk, vals[date][TICK[rk]], 2 * vals[date][TICK[rk]], 2 * vals[date][TICK[rk]] + 1, f"=B{i}*2", f"=C{i}+1",
             "b-" + rk, f"fixture_fonds|{TICK[rk]}|NAV") for i, rk in enumerate(ordre, start=2)]


def constants(p, eid):
    t = tableau(p, eid)
    assert t["content"]["rows"][0]["cells"]["c1"]["value"] == "Indice" and t["style"]["cellStyles"]["r2"]["c1"]["bold"] is True
    assert sorted(x["bindingId"] for x in t["bindings"]) == ["b-r2", "b-r3"]


VALS = {"2026-05-29": {"ZZF01 XX": 4, "ZZF02 XX": 6}, "2026-06-30": {"ZZF01 XX": 9, "ZZF02 XX": 3},
        "2026-07-31": {"ZZF01 XX": 1, "ZZF02 XX": 8}, "2026-08-31": {"ZZF01 XX": 10, "ZZF02 XX": 2}}


def test_d9_actualisation_collective_tri_sur_formules_recalculees(ouvrir):  # noqa: F811
    vals = json.loads(json.dumps(VALS))
    page, pid, eid = preparer(ouvrir, vals)
    regler(page, eid, "r2", "c3", "1re ligne = en-tête (fixe)", "menuitemcheckbox")
    regler(page, eid, "r2", "c3", "Décroissant", "menuitemradio")      # tri automatique sur la colonne de FORMULES
    p = enregistrer_et_lire(page, pid)
    assert etat(p, eid) == attendu(vals, "2026-08-31", ["r2", "r3"])     # CAC 20, Nasdaq 4
    actualiser(page, eid, "2026-07-31")                                  # CAC 1, Nasdaq 8 : Nasdaq doit passer en tête
    p = enregistrer_et_lire(page, pid)
    assert etat(p, eid) == attendu(vals, "2026-07-31", ["r3", "r2"]), etat(p, eid)
    constants(p, eid)
    preuve(page, "P10-18_D9_1_collective_nasdaq_en_tete")
    page.locator("[data-ref=btnUndo]").click()                          # une seule opération : valeurs + recalcul + tri
    assert etat(enregistrer_et_lire(page, pid), eid) == attendu(vals, "2026-08-31", ["r2", "r3"])
    page.locator("[data-ref=btnRedo]").click()
    assert etat(enregistrer_et_lire(page, pid), eid) == attendu(vals, "2026-07-31", ["r3", "r2"])
    actualiser(page, eid, "2026-06-30")                                  # CAC 9, Nasdaq 3 : classement de nouveau inversé
    assert etat(enregistrer_et_lire(page, pid), eid) == attendu(vals, "2026-06-30", ["r2", "r3"])
    regler(page, eid, "r2", "c4", "Croissant", "menuitemradio")          # dépendance indirecte (D = C + 1), croissant
    assert etat(enregistrer_et_lire(page, pid), eid) == attendu(vals, "2026-06-30", ["r3", "r2"])
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{eid}'] td[data-dm-row='r3']")
    actualiser(page, eid, "2026-05-29")                                  # CAC 4 (D 9), Nasdaq 6 (D 13) : CAC en tête
    p = enregistrer_et_lire(page, pid)
    assert etat(p, eid) == attendu(vals, "2026-05-29", ["r2", "r3"]), etat(p, eid)
    constants(p, eid)
    exporter(p, ["Indice", "CAC 40", "Nasdaq"], [["4", "8", "9"], ["6", "12", "13"]], "P10-18_D9_dataloader_formules.pptx")


def exporter(p, colonne_a, valeurs, nom):
    """Export PowerPoint natif (moteur réel) : ordre et valeurs recalculées, aucune métadonnée interne."""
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
        cree = projets.creer(r, p, "D9")
        rep = TestClient(creer_app(r)).post(f"/api/projets/{cree['projectId']}/export.pptx",
                                            json={"revision": cree["trame"]["revision"], "confirmations": ["origine-indisponible"]})
        assert rep.status_code == 200, rep.text
        octets = rep.content
    t = next(sh for sh in Presentation(io.BytesIO(octets)).slides[0].shapes if sh.has_table).table
    assert [t.cell(i, 0).text for i in range(len(t.rows))] == colonne_a
    assert [[re.sub(r"[\s,]00$", "", t.cell(i, j).text) for j in (1, 2, 3)] for i in (1, 2)] == valeurs
    xml = b"".join(zipfile.ZipFile(io.BytesIO(octets)).read(n) for n in zipfile.ZipFile(io.BytesIO(octets)).namelist() if n.endswith(".xml"))
    assert b"originalOrder" not in xml and b"headerRows" not in xml and b"fixture_fonds" not in xml
    if os.environ.get("TRAME_P10_PREUVES"):
        Path(os.environ["TRAME_P10_PREUVES"], nom).write_bytes(octets)


def test_d9_validation_individuelle_sidebar(ouvrir):  # noqa: F811
    vals = json.loads(json.dumps(VALS))
    page, pid, eid = preparer(ouvrir, vals)
    regler(page, eid, "r2", "c3", "1re ligne = en-tête (fixe)", "menuitemcheckbox")
    regler(page, eid, "r2", "c3", "Décroissant", "menuitemradio")
    ouvrir_sidebar_clic_droit(page, eid)
    cellule(page, "L2C2").click()                                        # CAC 40 seule : règle « 1 mois avant » (31/07 : 1)
    relier_et_choisir(page, "ZZF01 XX", "1m")
    valider(page)
    p = enregistrer_et_lire(page, pid)
    lignes = etat(p, eid)
    assert [x[0] for x in lignes] == ["r3", "r2"], lignes               # Nasdaq (4) devant CAC 40 (2) dès la validation
    assert lignes[1][1:4] == (1, 2, 3) and lignes[0][1:4] == (2, 4, 5)
    assert lignes[0][4:6] == ("=B2*2", "=C2+1") and lignes[1][4:6] == ("=B3*2", "=C3+1")
    constants(p, eid)
    preuve(page, "P10-18_D9_2_validation_individuelle")


def test_d9_actualiser_les_donnees_et_recalculer(ouvrir):  # noqa: F811
    vals = json.loads(json.dumps(VALS))
    page, pid, eid = preparer(ouvrir, vals)
    regler(page, eid, "r2", "c3", "1re ligne = en-tête (fixe)", "menuitemcheckbox")
    regler(page, eid, "r2", "c3", "Décroissant", "menuitemradio")
    enregistrer_et_lire(page, pid)
    vals["2026-08-31"] = {"ZZF01 XX": 1, "ZZF02 XX": 8}                  # même date, nouvelles valeurs de la source
    page.locator("[data-ref=btnRecalculate]").click()
    page.get_by_role("menuitem", name="Actualiser les données + recalculer", exact=True).click()
    expect(page.locator("[data-ref=calculationStatus]")).to_have_attribute("data-state", "fresh")
    p = enregistrer_et_lire(page, pid)
    assert etat(p, eid) == attendu(vals, "2026-08-31", ["r3", "r2"]), etat(p, eid)
    constants(p, eid)
    preuve(page, "P10-18_D9_3_actualiser_et_recalculer")
