"""P12-08 — bouton Perf du ruban, données synthétiques, horloge 31/08/2026.
Oracle : 108,31 / 108,26 − 1 pour ZZF01, 208,31 / 208,26 − 1 pour ZZF02 (formule du faux DataLoader, pas la valeur affichée).
"""
import os
import tempfile
import re
from pathlib import Path

from playwright.sync_api import expect

from test_phase5_sidebar_donnees import (  # noqa: F401
    trame, ouvrir, enregistrer_et_lire, tableau)
from test_p10_26_sidebar_dates import horloge, lier_niveau, valider, ouvrir_sidebar_clic_droit

PREUVES = Path(os.environ.get("P12_08_PREUVES", str(Path(tempfile.gettempdir()) / "trame-p12-08-preuves")))
ORACLE = {"ZZF01 XX": 108.31 / 108.26 - 1, "ZZF02 XX": 208.31 / 208.26 - 1}


def _empreinte(projet_json, element_id):
    t = tableau(projet_json, element_id)
    out = []
    for b in t["bindings"]:
        if not b.get("seriesId"):
            continue
        cel = next(r["cells"]["c1"] for r in t["content"]["rows"] if (r["cells"].get("c1") or {}).get("bindingId") == b["bindingId"])
        p = b.get("performance") or {}
        out.append((b["bindingId"], b["seriesId"], b.get("dateRule"), p.get("startRule"), p.get("anchor"), cel["value"]))
    return sorted(out, key=lambda x: x[0])


def shot(page, nom, selecteur=None):
    PREUVES.mkdir(parents=True, exist_ok=True)
    cible = page.locator(selecteur) if selecteur else page
    cible.screenshot(path=str(PREUVES / nom))


def test_ruban_perf_trois_acces_et_selection_perimee(ouvrir):
    page, projet, ids = ouvrir([{"nom": "Indices", "lignes": 4, "colonnes": 3}], reporting="1999-01-01")
    horloge(page)
    expect(page.locator(".dm-workspace-perf")).to_be_visible()
    shot(page, "perf-indisponible-clair.png", ".dm-workspace-ribbon")
    ouvrir_sidebar_clic_droit(page, ids[0])
    lier_niveau(page, "L1C1", "ZZF01 XX")
    valider(page)
    lier_niveau(page, "L2C1", "ZZF02 XX")
    valider(page)
    page.locator("[data-dm-element-id='%s'] td[data-dm-row='r1'][data-dm-col='c1']" % ids[0]).click()
    page.locator("[data-dm-element-id='%s'] td[data-dm-row='r2'][data-dm-col='c1']" % ids[0]).click(modifiers=["Shift"])
    expect(page.locator(".dm-workspace-perf.is-on")).to_have_count(0)
    shot(page, "perf-niveau-groupe-clair.png", ".dm-workspace-ribbon")
    page.locator(".dm-workspace-perf__caret").click()
    expect(page.locator(".dm-perf-panel")).to_be_visible()
    shot(page, "perf-menu-clair.png", ".dm-workspace-menu")
    page.locator(".dm-workspace-menu:not(.dm-anim-sortie) .dm-perf-chip", has_text=re.compile(r"^Performances$")).click()
    page.locator(".dm-workspace-menu:not(.dm-anim-sortie) .dm-perf-chip", has_text=re.compile(r"^5J$")).click()
    page.locator(".dm-workspace-menu:not(.dm-anim-sortie) .dm-perf-go").click()
    expect(page.locator(".dm-workspace-perf.is-on")).to_be_visible()
    shot(page, "perf-on-clair.png", ".dm-workspace-ribbon")
    page.evaluate("document.documentElement.setAttribute('data-theme','dark')")
    shot(page, "perf-on-sombre.png", ".dm-workspace-ribbon")
    page.locator(".dm-workspace-perf__caret").click()
    shot(page, "perf-menu-sombre.png", ".dm-workspace-menu")
    page.keyboard.press("Escape")
    page.evaluate("document.documentElement.setAttribute('data-theme','light')")
    lu = enregistrer_et_lire(page, projet)
    t = tableau(lu, ids[0])
    par_serie = {b["seriesId"].split("|")[1]: b for b in t["bindings"] if b.get("seriesId")}
    for ticker, attendu in ORACLE.items():
        b = par_serie[ticker]
        assert b["performance"]["anchor"] == "2026-08-31"
        assert b["performance"]["anchor"] != "1999-01-01"
        cel = next(r["cells"]["c1"] for r in t["content"]["rows"] if r["cells"].get("c1", {}).get("bindingId") == b["bindingId"])
        assert abs(cel["value"] - attendu) < 1e-12
    avant = _empreinte(lu, ids[0])
    page.locator("[data-ref=btnUndo]").click()
    page.locator("[data-ref=btnRedo]").click()
    lu_redo = enregistrer_et_lire(page, projet)
    assert _empreinte(lu_redo, ids[0]) == avant
    page.reload()
    page.wait_for_selector("[data-dm-element-id='%s']" % ids[0])
    lu_f5 = enregistrer_et_lire(page, projet)
    assert _empreinte(lu_f5, ids[0]) == avant
    page.locator("[data-dm-element-id='%s'] td[data-dm-row='r1'][data-dm-col='c1']" % ids[0]).click()
    page.locator(".dm-workspace-perf__main").click()
    expect(page.locator(".dm-workspace-perf.is-on")).to_have_count(0)
    page.locator("[data-dm-element-id='%s'] td[data-dm-row='r2'][data-dm-col='c1']" % ids[0]).click(modifiers=["Shift"])
    expect(page.locator(".dm-workspace-perf.is-mixed")).to_be_visible()
    shot(page, "perf-mixte-clair.png", ".dm-workspace-ribbon")
    page.locator(".dm-workspace-perf__main").click()
    expect(page.locator(".dm-perf-panel")).to_be_visible()
    page.keyboard.press("Escape")

    tenus = []

    def retenir(route):
        if "/donnees/points" in route.request.url:
            tenus.append(route)
            return
        route.continue_()

    page.route("**/donnees/points**", retenir)
    page.locator("[data-dm-element-id='%s'] td[data-dm-row='r2'][data-dm-col='c1']" % ids[0]).click()
    page.locator(".dm-workspace-perf__caret").click()
    page.locator(".dm-workspace-menu:not(.dm-anim-sortie) .dm-perf-chip", has_text=re.compile(r"^Niveau$")).click()
    page.locator(".dm-workspace-menu:not(.dm-anim-sortie) .dm-perf-chip", has_text=re.compile(r"^1J$")).click()
    page.locator(".dm-workspace-menu:not(.dm-anim-sortie) .dm-perf-go").click()
    page.wait_for_timeout(300)
    assert tenus, "la lecture des points doit être en cours"
    page.locator("[data-dm-element-id='%s'] td[data-dm-row='r1'][data-dm-col='c1']" % ids[0]).click()
    for route in list(tenus):
        route.continue_()
    page.wait_for_timeout(500)
    lu2 = enregistrer_et_lire(page, projet)
    t2 = tableau(lu2, ids[0])
    b2 = next(b for b in t2["bindings"] if b.get("seriesId", "").endswith("|ZZF02 XX|NAV"))
    assert b2.get("performance", {}).get("anchor") == "2026-08-31"
