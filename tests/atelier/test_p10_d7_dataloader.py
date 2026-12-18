"""P10-18 correctif D7 — tri des tableaux DataLoader dans le VRAI Workspace (10 - PHASE 10.md, N°10 / N°12).

Serveur Trame réel (faux DataLoader de test_phase5_sidebar_donnees), tableau aux VRAIES liaisons TRAME (bindings role cell,
seriesId fictif « ZZF0x XX », règle de date « report », observation). Seules les lectures d'historique sont simulées, à la
frontière HTTP de l'interface (/api/donnees/points) : le moteur de liaison, la sidebar, l'actualisation collective
(changement de date du reporting) et l'écriture atomique (applyTableAutomation) sont ceux de TRAME.
Scénario 1 : tri automatique décroissant, plusieurs actualisations, F5, Annuler / Rétablir, export PowerPoint.
Scénario 2 : réponse retardée + tri manuel pendant l'attente (protection Phase 9 reportingSnapshot conservée).
Scénario 3 : actualisation collective en échec (aucune écriture, aucun tri).
"""
import io
import json
import os
import re
import tempfile
import zipfile
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient
from playwright.sync_api import expect
from pptx import Presentation

from test_phase5_sidebar_donnees import (  # noqa: F401
    attendre_resultats, cellule, enregistrer_et_lire, ouvrir, ouvrir_sidebar_clic_droit, sidebar, tableau, trame,
)

MENU = ".dm-workspace-menu:not(.dm-anim-sortie):not(.dm-workspace-menu--sub)"
SOUS = ".dm-workspace-menu--sub"
TICKERS = {"ZZF01 XX": "CAC 40", "ZZF02 XX": "Nasdaq", "ZZF03 XX": "MSCI World"}
VALS = {"2026-05-29": {"ZZF01 XX": 9, "ZZF02 XX": 2, "ZZF03 XX": 4},
        "2026-06-30": {"ZZF01 XX": 1, "ZZF02 XX": 5, "ZZF03 XX": 7},
        "2026-07-31": {"ZZF01 XX": 10, "ZZF02 XX": 6, "ZZF03 XX": 3},
        "2026-08-31": {"ZZF01 XX": 2, "ZZF02 XX": 8, "ZZF03 XX": 4}}
SEED = """async ([pid, eid]) => {
  const p = await (await fetch('api/projets/' + pid)).json(), e = p.slides[0].elements.find(x => x.elementId === eid);
  const L = [['Indice', 'Performance'], ['CAC 40', 2, 'ZZF01 XX'], ['Nasdaq', 8, 'ZZF02 XX'], ['MSCI World', 4, 'ZZF03 XX']];
  e.content.rows.forEach((r, i) => {
    r.cells.c1 = {value: L[i][0], bindingId: null};
    if (!i) { r.cells.c2 = {value: L[0][1], bindingId: null}; return; }
    const bindingId = 'b-' + r.rowKey;
    e.bindings.push({bindingId, role: 'cell', label: L[i][0], seriesId: 'fixture_fonds|' + L[i][2] + '|NAV', universeId: 'fixture_fonds',
      dateRule: {kind: 'report'}, observation: {requested: '2026-08-31', observed: '2026-08-31'}});
    r.cells.c2 = {value: L[i][1], bindingId};
  });
  e.style.columnStyles.c1 = {align: 'left', widthRatio: null, format: {kind: 'text', decimals: 0, currency: null}};
  e.style.columnStyles.c2 = {align: 'right', widthRatio: null, format: {kind: 'percent', decimals: 1, currency: null}};
  e.style.cellStyles = {r2: {c1: {bold: true, color: '#7030A0'}}};   // style de la ligne CAC 40 : doit la suivre
  e.style.fontSizePt = 11;
  const r = await fetch('api/projets/' + pid, {method: 'PUT', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
  if (!r.ok) throw new Error(await r.text());
}"""


def preuve(page, nom):
    if os.environ.get("TRAME_P10_PREUVES"):
        d = Path(os.environ["TRAME_P10_PREUVES"]) / "captures"
        d.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(d / f"{nom}.png"), animations="disabled")


def preparer(ouvrir, etat):
    page, pid, ids = ouvrir([{"nom": "Indices", "lignes": 4, "colonnes": 2}])
    eid = ids[0]

    def points(route):
        serie = parse_qs(urlparse(route.request.url).query).get("serie", [""])[0]
        ticker = serie.split("|")[1] if serie.count("|") == 2 else ""
        if ticker not in TICKERS:
            return route.continue_()
        etat["lectures"].append(ticker)
        if etat.get("panne") == ticker:
            return route.fulfill(status=503, content_type="application/json", body=json.dumps({"detail": "Panne synthétique"}))
        corps = json.dumps({"points": [{"date": d, "value": VALS[d][ticker]} for d in sorted(VALS)]})
        if etat.get("retenir"):
            etat["retenues"].append((route, corps))
            return None
        return route.fulfill(status=200, content_type="application/json", body=corps)

    page.route("**/api/donnees/points?*", points)
    page.evaluate(SEED, [pid, eid])
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{eid}'] td[data-dm-row='r4']")
    if page.locator("[data-ref=btnDetect]").get_attribute("aria-checked") == "true":
        page.locator("[data-ref=btnDetect]").click()      # Repérage OFF : toute lecture observée vient de l'actualisation
    return page, pid, eid


def td(page, eid, rk, ck):
    return page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}'] td[data-dm-row='{rk}'][data-dm-col='{ck}']")


def menu_trier(page, eid, rk, ck, libelle, role="menuitem", echap=True):
    if echap:   # sans Échap : la sidebar (opération en cours) reste ouverte
        page.keyboard.press("Escape")
    cel = td(page, eid, rk, ck)
    cel.click()
    cel.click(button="right")
    expect(page.locator(MENU)).to_be_visible()
    page.locator(MENU).get_by_role("menuitem", name="Trier", exact=True).hover()
    # P12-02 : un seul tri ; anciens libellés du tri automatique → menu unique (rôle indifférent)
    libelle = {"Croissant": "Tri croissant", "Décroissant": "Tri décroissant", "Aucun": "Désactiver le tri"}.get(libelle, libelle)
    page.locator(SOUS).locator("[role^=menuitem]", has=page.locator(".dm-workspace-menu__label", has_text=re.compile("^" + re.escape(libelle)))).click()


def actualiser(page, eid, date, valider=True):
    """Actualisation collective réelle de toutes les cellules liées (« Actualiser les données liées »), puis validation.
    Réunification V115 : l'étape Dates de P10-26 (POC n°19) remplace le champ « date du reporting » de l'ancienne étape ;
    la règle « report » se lit à l'ancre PIT = date du jour à Paris, fixée ici à `date` (même date lue qu'avant)."""
    page.evaluate("d => { window.TRAME_PARIS_TODAY = d; }", date)
    ouvrir_sidebar_clic_droit(page, eid)
    sidebar(page).locator("[data-act=refresh]").click()
    page.wait_for_selector(".dm-tdp[data-step=dates]")
    if not valider:
        return
    expect(sidebar(page).locator("[data-act=apply]")).to_be_enabled()
    attendre_resultats(page)
    sidebar(page).locator("[data-act=apply]").click()
    page.wait_for_selector(".dm-tdp[data-step=grid]")


def lignes(p, eid):
    """[(libellé, rowKey, valeur, bindingId, seriesId, règle, observation)] des lignes de données, dans l'ordre affiché."""
    t = tableau(p, eid)
    b = {x["bindingId"]: x for x in t["bindings"]}
    out = []
    for r in t["content"]["rows"][1:]:
        c2 = r["cells"]["c2"]
        x = b.get(c2["bindingId"]) or {}
        out.append((r["cells"]["c1"]["value"], r["rowKey"], c2["value"], c2["bindingId"], x.get("seriesId"), x.get("dateRule"),
                    (x.get("observation") or {}).get("observed")))
    return out


def attendu(date, ordre):
    cle = {"CAC 40": ("r2", "ZZF01 XX"), "Nasdaq": ("r3", "ZZF02 XX"), "MSCI World": ("r4", "ZZF03 XX")}
    return [(lb, cle[lb][0], VALS[date][cle[lb][1]], "b-" + cle[lb][0], f"fixture_fonds|{cle[lb][1]}|NAV", {"kind": "report"}, date) for lb in ordre]


def identites_constantes(p, eid):
    """Ligne CAC 40 : style (gras, couleur) par rowKey ; format de colonne ; en-tête en tête ; aucune liaison dupliquée."""
    t = tableau(p, eid)
    assert t["content"]["rows"][0]["rowKey"] == "r1" and t["content"]["rows"][0]["cells"]["c1"]["value"] == "Indice"
    assert t["style"]["cellStyles"]["r2"]["c1"] == {"bold": True, "color": "#7030A0"}
    assert t["style"]["columnStyles"]["c2"]["format"] == {"kind": "percent", "decimals": 1, "currency": None}
    assert sorted(x["bindingId"] for x in t["bindings"]) == ["b-r2", "b-r3", "b-r4"]


def affiche(page, eid):
    return page.evaluate("""id => [...document.querySelectorAll(`.dm-workspace-slide [data-dm-element-id='${id}'] tbody tr`)]
        .slice(1).map(tr => tr.querySelector('td').textContent)""", eid)


def test_d7_tri_automatique_dataloader_plusieurs_actualisations_f5_undo_pptx(ouvrir):  # noqa: F811
    etat = {"lectures": [], "retenues": []}
    page, pid, eid = preparer(ouvrir, etat)
    # D1 dans un tableau DataLoader : en-tête textuel refusé tant qu'il n'est pas déclaré, puis tri réussi
    menu_trier(page, eid, "r2", "c2", "Tri décroissant")
    expect(page.locator(".dm-workspace-toast").last).to_contain_text("1re ligne = en-tête")
    menu_trier(page, eid, "r2", "c2", "1re ligne = en-tête (fixe)", role="menuitemcheckbox")
    # D2 : tri automatique décroissant, appliqué immédiatement, sans lecture DataLoader
    lus = len(etat["lectures"])
    menu_trier(page, eid, "r2", "c2", "Décroissant", role="menuitemradio")
    p = enregistrer_et_lire(page, pid)
    assert lignes(p, eid) == attendu("2026-08-31", ["Nasdaq", "MSCI World", "CAC 40"])
    assert tableau(p, eid)["content"]["sort"]["auto"] == {"columnKey": "c2", "direction": "desc"}
    assert len(etat["lectures"]) == lus                                   # le tri ne déclenche aucune lecture
    identites_constantes(p, eid)
    preuve(page, "P10-18_D7_1_dataloader_tri_auto_decroissant")
    # actualisation 1 : CAC 40 10 %, Nasdaq 6 %, MSCI World 3 %
    actualiser(page, eid, "2026-07-31")
    p1 = enregistrer_et_lire(page, pid)
    assert lignes(p1, eid) == attendu("2026-07-31", ["CAC 40", "Nasdaq", "MSCI World"])
    assert affiche(page, eid) == ["CAC 40", "Nasdaq", "MSCI World"]
    identites_constantes(p1, eid)
    preuve(page, "P10-18_D7_2_dataloader_apres_actualisation_1")
    # une seule opération d'historique (valeurs + tri) : Annuler rend l'état précédent complet, Rétablir le refait
    page.locator("[data-ref=btnUndo]").click()
    assert lignes(enregistrer_et_lire(page, pid), eid) == attendu("2026-08-31", ["Nasdaq", "MSCI World", "CAC 40"])
    page.locator("[data-ref=btnRedo]").click()
    assert lignes(enregistrer_et_lire(page, pid), eid) == attendu("2026-07-31", ["CAC 40", "Nasdaq", "MSCI World"])
    # actualisation 2 : nouvelles valeurs, liaisons toujours sur les bonnes cellules
    actualiser(page, eid, "2026-06-30")
    p2 = enregistrer_et_lire(page, pid)
    assert lignes(p2, eid) == attendu("2026-06-30", ["MSCI World", "Nasdaq", "CAC 40"])
    identites_constantes(p2, eid)
    # F5 : règle et en-tête conservés, actualisation 3 sur le tableau trié
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{eid}'] td[data-dm-row='r4']")
    td(page, eid, "r2", "c2").click(); td(page, eid, "r2", "c2").click(button="right")
    page.locator(MENU).get_by_role("menuitem", name="Trier", exact=True).hover()
    expect(page.locator(SOUS).get_by_role("menuitemradio", name=re.compile("^Tri décroissant"))).to_have_attribute("aria-checked", "true")
    expect(page.locator(SOUS).get_by_role("menuitemcheckbox", name="1re ligne = en-tête (fixe)")).to_have_attribute("aria-checked", "true")
    preuve(page, "P10-18_D7_3_sous_menu_trier_apres_F5")
    page.keyboard.press("Escape")
    actualiser(page, eid, "2026-05-29")
    p3 = enregistrer_et_lire(page, pid)
    assert lignes(p3, eid) == attendu("2026-05-29", ["CAC 40", "MSCI World", "Nasdaq"])
    identites_constantes(p3, eid)
    assert p3["reportingDate"] == "2026-08-31"   # V115 : l'étape Dates P10-26 ne réécrit plus la date du reporting (ancre Paris automatique)
    preuve(page, "P10-18_D7_4_dataloader_apres_F5_actualisation_3")
    # export PowerPoint natif du tableau DataLoader trié : ordre, valeurs, gras sur sa ligne, aucune métadonnée interne
    from config import Settings
    from trame import projets
    from trame_api import creer_app
    with tempfile.TemporaryDirectory() as tmp:
        r = Settings(data_dir=Path(tmp) / "data", dataloader_url="http://127.0.0.1:9/api", export_pdf=False, export_pptx=True)
        (r.data_dir / "images").mkdir(parents=True)
        cree = projets.creer(r, p3, "Tri DataLoader D7")
        rep = TestClient(creer_app(r)).post(f"/api/projets/{cree['projectId']}/export.pptx",
                                            json={"revision": cree["trame"]["revision"], "confirmations": ["origine-indisponible"]})
        assert rep.status_code == 200, rep.text
        octets = rep.content
    t = next(sh for sh in Presentation(io.BytesIO(octets)).slides[0].shapes if sh.has_table).table
    assert [t.cell(i, 0).text for i in range(len(t.rows))] == ["Indice", "CAC 40", "MSCI World", "Nasdaq"]
    assert [re.sub(r"\s", " ", t.cell(i, 1).text) for i in range(1, 4)] == ["9,0 %", "4,0 %", "2,0 %"]
    assert any(run.font.bold for para in t.cell(1, 0).text_frame.paragraphs for run in para.runs)
    xml = b"".join(zipfile.ZipFile(io.BytesIO(octets)).read(n) for n in zipfile.ZipFile(io.BytesIO(octets)).namelist() if n.endswith(".xml"))
    assert b"originalOrder" not in xml and b"headerRows" not in xml and b"fixture_fonds" not in xml and b"dm-workspace" not in xml
    if os.environ.get("TRAME_P10_PREUVES"):
        Path(os.environ["TRAME_P10_PREUVES"], "P10-18_D7_dataloader_trie.pptx").write_bytes(octets)


def test_d7_reponse_retardee_tri_pendant_l_attente_puis_actualisation_valide(ouvrir):  # noqa: F811
    etat = {"lectures": [], "retenues": []}
    page, pid, eid = preparer(ouvrir, etat)
    menu_trier(page, eid, "r2", "c2", "1re ligne = en-tête (fixe)", role="menuitemcheckbox")
    menu_trier(page, eid, "r2", "c2", "Décroissant", role="menuitemradio")
    avant = enregistrer_et_lire(page, pid)
    # 1. actualisation lancée, réponses retenues
    etat["retenir"] = True
    actualiser(page, eid, "2026-07-31", valider=False)
    for _ in range(50):
        if len(etat["retenues"]) >= 3:
            break
        page.wait_for_timeout(100)
    assert len(etat["retenues"]) >= 3, etat
    # 2. P12-02 : « Tri croissant » pendant l'attente = le tri actif devient croissant (plus de tri ponctuel distinct) ;
    #    sidebar toujours ouverte sur l'opération en cours : seul l'ordre change
    menu_trier(page, eid, "r2", "c2", "Tri croissant", echap=False)
    expect(sidebar(page)).to_have_attribute("data-step", "dates")
    assert affiche(page, eid) == ["CAC 40", "MSCI World", "Nasdaq"]
    # 3. réponses libérées puis validation : refus en bloc (projet changé pendant les lectures), rien appliqué
    etat["retenir"] = False
    for route, corps in etat["retenues"]:
        route.fulfill(status=200, content_type="application/json", body=corps)
    etat["retenues"].clear()
    attendre_resultats(page)
    expect(sidebar(page).locator("[data-act=apply]")).to_be_enabled()
    sidebar(page).locator("[data-act=apply]").click()
    # V115 (étape Dates P10-26) : la garde « présentation changée pendant les lectures » ne protège que le changement de la date
    # du reporting, que cette étape ne fait plus. Les valeurs sont écrites par IDENTITÉ de cellule (rowKey / columnKey / liaison) :
    # malgré le tri manuel intervenu pendant l'attente, chaque fonds reçoit SA valeur, puis la règle automatique est réappliquée.
    page.wait_for_selector(".dm-tdp[data-step=grid]")
    preuve(page, "P10-18_D7_5_reponse_retardee_ecrite_par_identite")
    apres = enregistrer_et_lire(page, pid)
    assert lignes(apres, eid) == attendu("2026-07-31", ["MSCI World", "Nasdaq", "CAC 40"])   # tri actif (croissant) réappliqué sur les valeurs écrites
    assert apres["reportingDate"] == avant["reportingDate"] == "2026-08-31"
    identites_constantes(apres, eid)
    # 4. nouvelle actualisation valide sur le tableau trié : tri actif (croissant) réappliqué
    page.keyboard.press("Escape")
    actualiser(page, eid, "2026-07-31")
    fin = enregistrer_et_lire(page, pid)
    assert lignes(fin, eid) == attendu("2026-07-31", ["MSCI World", "Nasdaq", "CAC 40"])
    identites_constantes(fin, eid)


def test_d7_actualisation_en_echec_aucune_ecriture_ni_tri(ouvrir):  # noqa: F811
    etat = {"lectures": [], "retenues": []}
    page, pid, eid = preparer(ouvrir, etat)
    menu_trier(page, eid, "r2", "c2", "1re ligne = en-tête (fixe)", role="menuitemcheckbox")
    menu_trier(page, eid, "r2", "c2", "Croissant", role="menuitemradio")
    enregistrer_et_lire(page, pid)
    page.reload()                                                          # historique neuf : aucune entrée possible
    page.wait_for_selector(f"[data-dm-element-id='{eid}'] td[data-dm-row='r4']")
    avant = enregistrer_et_lire(page, pid)
    assert lignes(avant, eid) == attendu("2026-08-31", ["CAC 40", "MSCI World", "Nasdaq"])
    etat["panne"] = "ZZF03 XX"
    actualiser(page, eid, "2026-07-31", valider=False)
    expect(sidebar(page)).to_contain_text(re.compile("Validation impossible|impossible|indisponible|Panne", re.I))   # V115 : libellé de l'étape P10-26
    preuve(page, "P10-18_D7_6_actualisation_en_echec")
    bouton = sidebar(page).locator("[data-act=apply]")
    if bouton.is_enabled():
        bouton.click()
    assert sidebar(page).get_attribute("data-step") == "dates"
    apres = enregistrer_et_lire(page, pid)
    assert apres["slides"] == avant["slides"] and apres["reportingDate"] == "2026-08-31"   # ni valeur, ni liaison, ni tri
    expect(page.locator("[data-ref=btnUndo]")).to_be_disabled()
