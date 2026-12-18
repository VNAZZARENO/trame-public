"""Date d'arrêté « clôture de la veille » (pitAnchor, 08/12/2026) dans le VRAI Workspace : lundi 07/12 (horloge injectée), l'actualisation
complète s'ancre au vendredi 04/12 ; la clôture du 07/12, déjà présente dans les données, n'est pas lue ; la métadonnée de dernière
actualisation vaut 04/12. Sans pitAnchor : ancre du jour (07/12). Scène et faux DataLoader de test_p11_08_workspace."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import expect

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_p11_08_workspace import CREER, STATUT, actualiser_tout, etat  # noqa: E402
from test_p11_10_workspace import enregistrer, env, ouvrir, projet  # noqa: E402,F401

SERIES = {"ZZF01 XX": {"2026-11-27": 11.0, "2026-12-04": 12.0, "2026-12-07": 99.0},
          "ZZF02 XX": {"2026-06-30": 3.0}}


def scene(ouvrir, env, arrete):
    page, _ = ouvrir(scene=False)
    page.add_init_script("window.TRAME_PARIS_TODAY = '2026-12-07';")

    def points(route):
        serie = parse_qs(urlparse(route.request.url).query).get("serie", [""])[0]
        t = serie.split("|")[1] if serie.count("|") == 2 else ""
        if t not in SERIES:
            return route.continue_()
        return route.fulfill(status=200, content_type="application/json",
                             body=json.dumps({"points": [{"date": d, "value": v} for d, v in sorted(SERIES[t].items())]}))

    page.route("**/api/donnees/points?*", points)
    pid = page.evaluate(CREER)
    if arrete:
        page.evaluate("""async id => { const p = await (await fetch('api/projets/' + id)).json(); p.pitAnchor = 'previous-business-day';
          const r = await fetch('api/projets/' + id, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ projet: p, auteur: 'Test', base: p.trame.revision, calculationContract: 'trame-calc-1' }) });
          if (!r.ok) throw Error(await r.text()); }""", pid)
    page.goto(env["base"] + "/projets/" + pid)
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='tp'] td[data-dm-row='r3']")
    if page.locator("[data-ref=btnDetect]").get_attribute("aria-checked") == "true":
        page.locator("[data-ref=btnDetect]").click()
    return page, pid


def test_arrete_a_la_cloture_de_la_veille(ouvrir, env):
    page, pid = scene(ouvrir, env, True)
    assert page.evaluate("DeckMaker.tableData.parisNow()") == "2026-12-04"
    actualiser_tout(page)
    expect(page.locator(STATUT)).to_have_attribute("data-state", "fresh", timeout=20000)
    assert "clôture de la veille (04/12/2026)" in page.locator(STATUT).get_attribute("title")
    apres = etat(enregistrer(page, pid))
    assert apres["obs"]["b1"] == {"requested": "2026-12-04", "observed": "2026-12-04"} and apres["c2"][1] == 12.0   # jamais 99 (07/12)
    assert apres["reportingDate"] == "2026-12-04" and projet(page, pid)["pitAnchor"] == "previous-business-day"


def test_sans_arrete_ancre_du_jour(ouvrir, env):
    page, pid = scene(ouvrir, env, False)
    actualiser_tout(page)
    expect(page.locator(STATUT)).to_have_attribute("data-state", "fresh", timeout=20000)
    apres = etat(enregistrer(page, pid))
    assert apres["obs"]["b1"] == {"requested": "2026-12-07", "observed": "2026-12-07"} and apres["c2"][1] == 99.0
    assert apres["reportingDate"] == "2026-12-07"
