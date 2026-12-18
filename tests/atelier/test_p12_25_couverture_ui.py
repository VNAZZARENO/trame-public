"""P12-25 — « Couverture : X/Y » dans le bloc « Historique des données » (étape Dates ; données synthétiques du faux DataLoader).

ZZHOT XX : série MENSUELLE (fins de mois, janvier 2024 → juillet 2026). ZZF01 XX : série QUOTIDIENNE aux jours ouvrés, SANS calendrier de cotation
connu : l'indicateur doit afficher « n/d » (jamais une estimation). Horloge Paris = 31/08/2026."""
import os
from pathlib import Path

from playwright.sync_api import expect

from test_phase5_sidebar_donnees import trame, ouvrir, sidebar, cellule, relier, ouvrir_sidebar_clic_droit  # noqa: F401
from test_p10_26_sidebar_dates import horloge, attendre_lecture, lier_niveau, ds

CAPTURES = Path(os.environ["TRAME_P12_25_CAPTURES"]) if os.environ.get("TRAME_P12_25_CAPTURES") else None


def _capture(page, nom):
    if CAPTURES:
        CAPTURES.mkdir(parents=True, exist_ok=True)
        sidebar(page).locator(".chartbox").screenshot(path=str(CAPTURES / f"{nom}.png"))


def _couverture(page):
    return ds(page, "covind").inner_text().strip()


def test_couverture_mensuelle_quotidienne_et_mise_a_jour_de_la_periode(ouvrir):
    page, _projet, ids = ouvrir([{"nom": "T", "lignes": 2, "colonnes": 2}])
    horloge(page)
    ouvrir_sidebar_clic_droit(page, ids[0])
    lier_niveau(page, "L1C1", "ZZF01 XX")
    # Date unique (Performances OFF) : aucune période, aucun indicateur
    assert ds(page, "perf").get_attribute("aria-checked") == "false"
    expect(ds(page, "covind")).to_have_text("")
    assert not ds(page, "covind").is_visible()

    # Série quotidienne sans calendrier de cotation : « n/d », jamais une estimation (week-ends / jours fériés indistinguables d'un manque)
    ds(page, "perf").click()
    attendre_lecture(page)
    sidebar(page).locator("[data-ds-preset='1m']").click()
    attendre_lecture(page)
    assert _couverture(page) == "Couverture : n/d"
    assert "Calendrier de cotation indisponible" in ds(page, "covind").get_attribute("title")
    assert ds(page, "covind").get_attribute("data-state") == "unavailable"
    assert "Disponibles" in ds(page, "coverage").inner_text()          # le texte existant de la frise reste inchangé
    _capture(page, "quotidienne-nd")
    sidebar(page).locator("[data-act=cancel]").click()
    page.wait_for_selector(".dm-tdp[data-step=grid]")

    # Série mensuelle : X/Y sur les mois ENTIERS de la période ; se met à jour à chaque changement de période
    cellule(page, "L1C2").click()
    relier(page, "ZZHOT XX")
    attendre_lecture(page)
    if ds(page, "perf").get_attribute("aria-checked") != "true":
        ds(page, "perf").click()
        attendre_lecture(page)
    attendu = {"3m": "Couverture : 2/3",     # 31/05 → 31/08 : juin, juillet, août entiers ; août (31/08) pas encore observé
               "6m": "Couverture : 5/6",     # 28/02 → 31/08 : mars … août ; août manquant
               "1y": "Couverture : 11/12"}   # 31/08/2025 → 31/08/2026 : sept. 2025 … août 2026 ; août manquant
    for preset, texte in attendu.items():
        sidebar(page).locator(f"[data-ds-preset='{preset}']").click()
        attendre_lecture(page)
        page.wait_for_function("t => document.querySelector('.dm-ds [data-ds=covind]').textContent.trim() === t", arg=texte)
        assert ds(page, "covind").get_attribute("data-state") == "ok"
        assert "fréquence native" in ds(page, "covind").get_attribute("title")
    _capture(page, "mensuelle-11-sur-12")
    # discret : même ligne que « Disponibles », aligné à droite du bloc, taille de la légende
    boite = page.evaluate("""() => { const c = document.querySelector('.dm-ds .chartbox'), i = document.querySelector('.dm-ds [data-ds=covind]'), d = document.querySelector('.dm-ds [data-ds=coverage]');
      const rc = c.getBoundingClientRect(), ri = i.getBoundingClientRect(), rd = d.getBoundingClientRect();
      return { droite: rc.right - ri.right, memeLigne: Math.abs(ri.top - rd.top) < 6, apresGauche: ri.left > rd.left, taille: getComputedStyle(i).fontSize }; }""")
    assert boite["memeLigne"] and boite["apresGauche"] and boite["droite"] < 24 and boite["taille"] == "11px", boite
