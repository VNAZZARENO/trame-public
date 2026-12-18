"""P11-08 — PIT automatique dans le VRAI Workspace (horloge Europe/Paris injectée, faux DataLoader à la frontière /api/donnees/points).

Scène synthétique : tableau « tp » : c2/r2 = liaison RELATIVE (règle « report », série ZZF01), c2/r3 = liaison à DATE FIXE (30/06/2026, série ZZF02) ;
présentation « ancienne » : reportingDate manuelle 2026-08-31 SANS marqueur pitContract. Observations postérieures au PIT présentes (look-ahead).
1. Actualisation complète traversant minuit : ancre UNIQUE (01/12), valeurs sans observation future, date fixe immobile, métadonnée de dernière
   actualisation écrite (jamais la date manuelle), Undo / Redo, sauvegarde, F5.
2. Retour de focus après minuit : statut « à actualiser », aucune lecture, aucune écriture.
3. Échec de lecture : rien n'est écrit (valeurs, métadonnée), statut d'échec.
4. Exports PDF et PPTX réels : avertissement informatif, jamais bloquant.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import expect

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_p11_10_workspace import element, enregistrer, env, ouvrir, projet  # noqa: E402,F401
from trame import regles_dates  # noqa: E402

PREUVES = os.environ.get("TRAME_P1108_PREUVES")
SERIES = {"ZZF01 XX": {"2026-08-31": 10.0, "2026-11-27": 11.0, "2026-11-30": 12.0, "2026-12-02": 99.0},      # 12/02 = FUTUR du PIT 12/01
          "ZZF02 XX": {"2026-06-30": 3.0, "2026-11-30": 55.0}}
STATUT = "[data-ref=calculationStatus]"

CREER = """async () => {
  const U = DeckMaker.utils;
  const p = await (await fetch('api/projets', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ nom: 'P11-08 PIT automatique (synthétique)', auteur: 'Test' }) })).json();
  const projet = await (await fetch('api/projets/' + p.projectId)).json();
  const e = U.createElement('table'); e.elementId = 'tp'; e.layout = { x: .05, y: .1, width: .5, height: .3, rotation: 0 };
  const proto = structuredClone(e.style.columnStyles.c1);
  e.content.columns = [{ columnKey: 'c1', header: 'Fonds' }, { columnKey: 'c2', header: 'Valeur' }];
  const NUM = { kind: 'number', decimals: 2, currency: null };
  e.style.columnStyles = { c1: Object.assign(structuredClone(proto), { format: { kind: 'text' }, align: 'left' }), c2: Object.assign(structuredClone(proto), { format: NUM, align: 'right' }) };
  e.content.rows = [['Fonds', 'Valeur'], ['CAC (relatif)', 10], ['Nasdaq (date fixe)', 3]].map((v, i) => ({ rowKey: 'r' + (i + 1),
    cells: { c1: { value: v[0], bindingId: null }, c2: { value: v[1], bindingId: null } } }));
  e.content.sort = { headerRows: ['r1'] };
  e.bindings = [
    { bindingId: 'b1', role: 'cell', label: 'CAC relatif', seriesId: 'fixture_fonds|ZZF01 XX|NAV', universeId: 'fixture_fonds',
      dateRule: { kind: 'report' }, observation: { requested: '2026-08-31', observed: '2026-08-31' } },
    { bindingId: 'b2', role: 'cell', label: 'Nasdaq fixe', seriesId: 'fixture_fonds|ZZF02 XX|NAV', universeId: 'fixture_fonds',
      dateRule: { kind: 'fixed', date: '2026-06-30' }, observation: { requested: '2026-06-30', observed: '2026-06-30' } }];
  e.content.rows[1].cells.c2.bindingId = 'b1'; e.content.rows[2].cells.c2.bindingId = 'b2';
  projet.slides[0].elements = [e];
  projet.reportingDate = '2026-08-31';          // ancienne date de reporting MANUELLE (aucun marqueur pitContract)
  const r = await fetch('api/projets/' + p.projectId, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ projet, auteur: 'Test', base: projet.trame.revision, calculationContract: 'trame-calc-1' }) });
  if (!r.ok) throw Error(await r.text());
  return p.projectId;
}"""


def preuve(page, nom, donnees=None):
    if not PREUVES:
        return
    d = Path(PREUVES)
    (d / "captures").mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(d / "captures" / f"{nom}.png"), animations="disabled")
    if donnees is not None:
        (d / "donnees").mkdir(parents=True, exist_ok=True)
        (d / "donnees" / f"{nom}.json").write_text(json.dumps(donnees, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")


def ouvrir_scene(ouvrir, env, panne=False, minuit_pendant_les_lectures=False):
    page, _ = ouvrir(scene=False)
    page.add_init_script("window.TRAME_PARIS_TODAY = '2026-12-01';")                      # horloge Paris déterministe (navigations suivantes)
    appels = []

    def points(route):
        serie = parse_qs(urlparse(route.request.url).query).get("serie", [""])[0]
        t = serie.split("|")[1] if serie.count("|") == 2 else ""
        if t not in SERIES:
            return route.continue_()
        appels.append(t)
        if panne:
            return route.fulfill(status=500, content_type="application/json", body='{"detail":"panne simulée"}')
        if minuit_pendant_les_lectures and len(appels) == 1:
            page.evaluate("window.TRAME_PARIS_TODAY = '2026-12-02'")                       # minuit passe PENDANT les lectures
        return route.fulfill(status=200, content_type="application/json", body=json.dumps({"points": [{"date": d, "value": v} for d, v in sorted(SERIES[t].items())]}))

    page.route("**/api/donnees/points?*", points)
    pid = page.evaluate(CREER)
    page.goto(env["base"] + "/projets/" + pid)
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='tp'] td[data-dm-row='r3']")
    if page.locator("[data-ref=btnDetect]").get_attribute("aria-checked") == "true":
        page.locator("[data-ref=btnDetect]").click()                                       # Repérage OFF : aucune vérification de statut en lecture
    return page, pid, appels


def actualiser_tout(page):
    page.locator("[data-ref=btnRecalculate]").click()
    page.get_by_role("menuitem", name="Actualiser les données + recalculer", exact=True).click()


def etat(p):
    t = element(p, "tp")
    b = {x["bindingId"]: x for x in t["bindings"]}
    return {"c2": [r["cells"]["c2"]["value"] for r in t["content"]["rows"]], "obs": {k: v["observation"] for k, v in b.items()},
            "reportingDate": p.get("reportingDate"), "pitContract": p.get("pitContract")}


def test_actualisation_complete_minuit_metadonnee_undo_f5_focus(ouvrir, env, monkeypatch):
    page, pid, appels = ouvrir_scene(ouvrir, env, minuit_pendant_les_lectures=True)
    avant = etat(enregistrer(page, pid))
    assert avant["reportingDate"] == "2026-08-31" and avant["pitContract"] is None                                 # ancienne date manuelle, intacte à l'ouverture
    assert "aucune enregistrée" in page.locator(STATUT).get_attribute("title")                                    # jamais prise pour une actualisation
    assert avant["c2"] == [None, 10, 3] or avant["c2"][1:] == [10, 3]
    preuve(page, "01_avant_actualisation", avant)

    actualiser_tout(page)
    expect(page.locator(STATUT)).to_have_attribute("data-state", "fresh", timeout=20000)
    assert len(appels) == 2                                                                                         # une lecture par série
    p = enregistrer(page, pid)
    apres = etat(p)
    assert apres["obs"]["b1"] == {"requested": "2026-12-01", "observed": "2026-11-30"}                              # ancre UNIQUE malgré minuit, jamais 12/02
    assert apres["c2"][1] == 12.0                                                                                   # ni l'observation future (99), ni 11/27
    assert apres["obs"]["b2"] == {"requested": "2026-06-30", "observed": "2026-06-30"} and apres["c2"][2] == 3.0    # date fixe : indépendante du PIT
    assert apres["reportingDate"] == "2026-12-01" and apres["pitContract"] == "trame-pit-1"                         # métadonnée : ancre de l'opération
    assert "Dernière actualisation complète : 01/12/2026" in page.locator(STATUT).get_attribute("title")
    assert element(p, "tp")["bindings"][0]["seriesId"] == "fixture_fonds|ZZF01 XX|NAV"                              # liaisons et séries intactes
    preuve(page, "02_apres_actualisation", apres)

    page.locator("[data-ref=btnUndo]").click()                                                                      # une seule opération d'historique
    annule = etat(enregistrer(page, pid))
    assert annule["c2"] == avant["c2"] and annule["reportingDate"] == "2026-08-31" and annule["pitContract"] is None
    page.locator("[data-ref=btnRedo]").click()
    assert etat(enregistrer(page, pid)) == apres

    # F5 : la métadonnée est relue, l'ancre courante (12/02 à l'écran) n'est jamais écrite à l'ouverture
    page.reload()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='tp'] td[data-dm-row='r3']")
    assert etat(projet(page, pid)) == apres
    assert "Dernière actualisation complète : 01/12/2026" in page.locator(STATUT).get_attribute("title")

    # retour de focus après minuit : présentation « à actualiser », aucune lecture, aucune écriture
    n = len(appels)
    page.evaluate("window.TRAME_PARIS_TODAY = '2026-12-02'")
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    expect(page.locator(STATUT)).to_have_attribute("data-state", "stale")
    assert "02/12/2026" in page.locator(STATUT).inner_text() and "rien n'est modifié automatiquement" in page.locator(STATUT).inner_text()
    assert len(appels) == n and etat(projet(page, pid)) == apres
    preuve(page, "03_focus_apres_minuit")

    # exports réels : avertissement informatif (jamais bloquant) tant que la date de référence a changé, puis rien quand elle est à jour
    rev = projet(page, pid)["trame"]["revision"]
    monkeypatch.setattr(regles_dates, "_aujourd_hui_paris", lambda: "2026-12-02")
    rapport = page.request.post(f"{env['base']}/api/projets/{pid}/export/rapport", data={"revision": rev, "confirmations": []})
    assert rapport.ok, rapport.text()
    avert = [a for a in rapport.json()["avertissements"] if a["code"] == "donnees-a-actualiser"]
    assert len(avert) == 1 and "01/12/2026" in avert[0]["message"] and "02/12/2026" in avert[0]["message"] and avert[0]["niveau"] == "info"
    pptx = page.request.post(f"{env['base']}/api/projets/{pid}/export.pptx", data={"revision": rev, "confirmations": []})
    assert pptx.ok and pptx.body()[:2] == b"PK"                                                                    # non bloquant
    controle = page.request.post(f"{env['base']}/api/projets/{pid}/export-pdf/controle", data={"revision": rev})
    assert controle.ok, controle.text()
    assert any(a["code"] == "donnees-a-actualiser" for a in controle.json()["avertissements"])                      # même avertissement côté PDF
    pdf = page.request.post(f"{env['base']}/api/projets/{pid}/export.pdf", data={"revision": rev})
    assert pdf.ok and pdf.body()[:5] == b"%PDF-"
    assert etat(projet(page, pid)) == apres                                                                         # l'export n'a rien modifié
    monkeypatch.setattr(regles_dates, "_aujourd_hui_paris", lambda: "2026-12-01")
    rapport = page.request.post(f"{env['base']}/api/projets/{pid}/export/rapport", data={"revision": rev, "confirmations": []})
    assert not [a for a in rapport.json()["avertissements"] if a["code"] == "donnees-a-actualiser"]                  # à jour : aucun avertissement
    if PREUVES:
        d = Path(PREUVES) / "exports"
        d.mkdir(parents=True, exist_ok=True)
        (d / "P11-08_synthetique.pptx").write_bytes(pptx.body())
        (d / "P11-08_synthetique.pdf").write_bytes(pdf.body())


def test_echec_de_lecture_rien_n_est_ecrit_et_jamais_a_jour(ouvrir, env):
    page, pid, appels = ouvrir_scene(ouvrir, env, panne=True)
    avant = etat(enregistrer(page, pid))
    actualiser_tout(page)
    expect(page.locator(STATUT)).to_have_attribute("data-state", "failure", timeout=20000)
    p = enregistrer(page, pid)
    assert etat(p) == avant                                                                                         # valeurs, observations, métadonnée : inchangées
    assert p.get("pitContract") is None and p["reportingDate"] == "2026-08-31"                                      # aucune « actualisation complète » inventée
    assert "aucune enregistrée" in page.locator(STATUT).get_attribute("title")
    preuve(page, "04_echec_de_lecture", etat(p))


def test_plus_de_champ_pit_manuel_dans_l_etape_dates(ouvrir, env):
    page, pid, _ = ouvrir_scene(ouvrir, env)
    cel = page.locator(".dm-workspace-slide [data-dm-element-id='tp'] td[data-dm-row='r2'][data-dm-col='c2']")
    cel.click()
    cel.click(button="right")
    page.get_by_role("menuitem", name="Ouvrir Données", exact=True).click()
    page.wait_for_selector(".dm-tdp")
    html = page.locator(".dm-tdp").inner_html()
    for interdit in ('data-input="ref-mode"', 'data-input="ref-date"', 'data-input="reporting', "Date du reporting"):
        assert interdit not in html, interdit
    preuve(page, "05_panneau_donnees_sans_pit_manuel")
