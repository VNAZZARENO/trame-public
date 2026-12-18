"""P10-26 — captures de la sidebar TRAME pour la comparaison avec le POC n°19 (écrites seulement si TRAME_P10_26_CAPTURES est défini ; données synthétiques)."""
import os
from pathlib import Path

import pytest

from test_phase5_sidebar_donnees import trame, ouvrir, sidebar, cellule, ouvrir_sidebar_clic_droit  # noqa: F401
from test_p10_26_sidebar_dates import horloge, ds, attendre_lecture
from test_p10_26_sidebar_dates import lier_trois


@pytest.mark.skipif(not os.environ.get("TRAME_P10_26_CAPTURES"), reason="captures non demandées")
@pytest.mark.parametrize("theme", ["sombre", "clair"])
def test_captures_etats(ouvrir, theme):
    sortie = Path(os.environ["TRAME_P10_26_CAPTURES"])
    sortie.mkdir(parents=True, exist_ok=True)
    page, projet, ids = ouvrir([{"nom": "T", "lignes": 4, "colonnes": 3}])
    horloge(page)
    page.evaluate("t => document.documentElement.setAttribute('data-theme', t)", "dark" if theme == "sombre" else "light")
    lier_trois(page, ids)
    d = sidebar(page)

    def cap(nom):
        page.wait_for_timeout(250)
        d.screenshot(path=str(sortie / f"trame_{theme}_{nom}.png"))

    cap("01_niveau_off")
    d.locator("[data-ds=perf]").click(); cap("02_performance_on")
    d.locator("[data-ds=scope]").select_option("r2|c1"); d.locator("[data-ds-preset='1m']").click(); cap("03_individuel")
    d.locator("[data-ds=scope]").select_option("all"); cap("04_multi_perso")
    d.locator("[data-ds-preset='custom']").click(); cap("05_menu_personnalise")
    d.locator("[data-ds=fixed]").click(); d.locator("[data-ds-date='fixedStart']").fill("2026-08-10"); d.locator("[data-ds-date='fixedStart']").press("Tab"); cap("06_date_fixe")
    d.locator("[data-ds=gear]").click(); cap("07_options_avancees")
    d.locator("[data-ds=gear]").click(); d.locator("[data-ds=zoomout]").click(); cap("08_frise_complete")
    d.locator("[data-ds=zoomin]").click()
    d.locator("[data-ds=scope]").select_option("r3|c1")
    d.locator("[data-ds-date='fixedStart']").fill("2024-06-01"); d.locator("[data-ds-date='fixedStart']").press("Tab")
    d.locator("[data-ds=scope]").select_option("all"); cap("09_erreur_disponibilite")
