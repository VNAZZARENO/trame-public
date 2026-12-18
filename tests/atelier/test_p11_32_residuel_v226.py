"""Micro-patch V226 : (1) représentation de prélèvement jamais périmée (tentatives épuisées = refus, rien d'enregistré) ;
(2) un clic hors du gestionnaire de palettes n'abandonne pas un brouillon modifié. Même fichier rejoué avant (V224, doit échouer) et après (V226)."""
from __future__ import annotations

import re

import pytest
from playwright.sync_api import expect, sync_playwright

from config import Settings
from trame import themes
import test_p11_32_anomalies as A
import test_p11_32_pipette as T

# Chaque reconstruction de la représentation est invalidée PENDANT son propre rendu (la slide « change sans cesse ») : déterministe, sans dépendance à un minuteur.
CHURN_INIT = """
window.__rasters = 0; window.__churn = false;
const _ser = XMLSerializer.prototype.serializeToString;
XMLSerializer.prototype.serializeToString = function (n) {
  const out = _ser.apply(this, arguments);
  if (typeof out === 'string' && out.indexOf('dm-pipette-raster') !== -1) {
    window.__rasters++;
    if (window.__churn) { const s = document.querySelector('.dm-workspace-slide'); if (s) s.setAttribute('data-churn', String(performance.now())); }
  }
  return out;
};
"""


@pytest.fixture(autouse=True)
def _dataloader_injoignable(monkeypatch):
    monkeypatch.setenv("TRAME_DATALOADER_URL", "http://127.0.0.1:9/api")


@pytest.mark.parametrize("browser_name", ["chromium", "firefox"])
def test_tentatives_epuisees_refus_puis_reconstruction_reussie(tmp_path, browser_name):
    data_dir, pid_a, srv = A._env(tmp_path)
    errors, posts = [], []
    try:
        with T._browser_lock(), sync_playwright() as pw:
            browser = getattr(pw, browser_name).launch()
            ctx = browser.new_context(viewport={"width": 1366, "height": 820})
            ctx.add_init_script(CHURN_INIT)
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.route("**/api/themes/pipette", lambda r: (posts.append(1) if r.request.method == "POST" else None, r.continue_())[1])
            page.goto(f"http://127.0.0.1:{srv.port}/projets/{pid_a}", wait_until="networkidle")
            btn = page.get_by_role("button", name="Pipette de couleurs")
            undo = page.get_by_role("button", name="Annuler")
            btn.click()
            A._hover_tip(page, '.dm-workspace-el[data-dm-element-id="el_shape"]')
            n0 = page.evaluate("() => window.__rasters")

            # 1. la slide change sans cesse : les tentatives s'épuisent, le prélèvement est REFUSÉ, rien n'est enregistré, la session reste active
            page.evaluate("() => { window.__churn = true; document.querySelector('.dm-workspace-slide').setAttribute('data-churn', 'init'); }")   # la slide change : la représentation est périmée
            page.mouse.down(); page.mouse.up()
            expect(page.get_by_text(re.compile("réessayez"))).to_be_visible()
            n1 = page.evaluate("() => window.__rasters")
            assert 1 <= n1 - n0 <= 4, f"nombre de reconstructions inattendu : {n1 - n0}"   # 1 + 3 relances, pas davantage
            assert posts == [], "aucune requête d'enregistrement ne doit partir"
            assert themes.lire(Settings(data_dir=data_dir)).get("pipette", []) == []
            expect(btn).to_have_attribute("aria-pressed", "true")
            expect(undo).to_be_disabled()

            # 2. la slide se stabilise : nouvel essai, reconstruction réussie, couleur fidèle enregistrée
            page.evaluate("() => { window.__churn = false; }")
            page.wait_for_timeout(300)
            page.mouse.down(); page.mouse.up()
            expect(btn).to_have_attribute("aria-pressed", "false")
            assert A._wait(lambda: len(themes.lire(Settings(data_dir=data_dir)).get("pipette", [])) == 1)
            assert T._hex_close(themes.lire(Settings(data_dir=data_dir))["pipette"][0], "#12AB34")
            assert posts == [1]
            browser.close()
    finally:
        srv.stop()
    assert errors == [], errors


@pytest.mark.parametrize("browser_name", ["chromium", "firefox"])
def test_clic_exterieur_gestionnaire_avec_et_sans_brouillon(tmp_path, browser_name):
    data_dir, pid_a, srv = A._env(tmp_path)
    errors = []
    try:
        with T._browser_lock(), sync_playwright() as pw:
            browser = getattr(pw, browser_name).launch()
            page = browser.new_context(viewport={"width": 1366, "height": 820}).new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"http://127.0.0.1:{srv.port}/projets/{pid_a}", wait_until="networkidle")
            T._click_element_center(page, "el_shape")

            def manager():
                page.get_by_role("button", name="Remplissage : choisir une couleur").click()
                page.locator(".dm-palette").get_by_role("button", name="Gérer les palettes de couleurs").click()
                dlg = page.locator(".dm-palmgr")
                expect(dlg).to_be_visible()
                return dlg

            # sans modification : le clic extérieur ferme
            dlg = manager()
            page.mouse.click(8, 8)
            expect(page.locator(".dm-palmgr")).to_have_count(0)
            # avec modification : la fenêtre reste ouverte, avertissement, rien d'enregistré
            rev = themes.lire(Settings(data_dir=data_dir))["revision"]
            page.keyboard.press("Escape")
            dlg = manager()
            dlg.get_by_role("button", name="Nouvelle palette").click()
            dlg.get_by_label("Nom de la palette").fill("Brouillon")
            page.mouse.click(8, 8)
            expect(dlg).to_be_visible()
            expect(dlg.locator(".dm-palmgr__conflict")).to_contain_text("non enregistrées")
            assert dlg.get_by_label("Nom de la palette").input_value() == "Brouillon"
            assert themes.lire(Settings(data_dir=data_dir))["revision"] == rev
            # Annuler reste l'abandon explicite
            dlg.get_by_role("button", name="Annuler", exact=True).click()
            expect(page.locator(".dm-palmgr")).to_have_count(0)
            assert "customPalettes" not in themes.lire(Settings(data_dir=data_dir))
            browser.close()
    finally:
        srv.stop()
    assert errors == [], errors
