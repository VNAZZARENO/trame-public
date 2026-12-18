"""P11-32 (contre-audit V220) : anomalie A (sessions de prélèvement concurrentes) et anomalie B (représentation périmée de la slide).

Le même fichier est rejoué AVANT correction (V220, doit échouer) et APRÈS (V224, doit réussir) : il n'utilise que les éléments d'interface communs aux deux versions.
Données synthétiques, serveur local isolé, verrou navigateur partagé.
"""
from __future__ import annotations

import re
import time

import pytest
from playwright.sync_api import expect, sync_playwright

from config import Settings
from trame import themes
import test_p11_32_pipette as T

@pytest.fixture(autouse=True)
def _dataloader_injoignable(monkeypatch):
    """Sécurité : aucune requête vers un DataLoader réel (ni production ni local) ; le serveur de test pointe vers un port fermé."""
    monkeypatch.setenv("TRAME_DATALOADER_URL", "http://127.0.0.1:9/api")


SCALE_JS = "() => parseFloat(getComputedStyle(document.querySelector('.dm-workspace-slide')).getPropertyValue('--dm-workspace-scale'))"
COUNT_INIT = """
window.__rasters = 0;
const _ser = XMLSerializer.prototype.serializeToString;
XMLSerializer.prototype.serializeToString = function (n) { const out = _ser.apply(this, arguments); if (typeof out === 'string' && out.indexOf('dm-pipette-raster') !== -1) window.__rasters++; return out; };
"""


def _env(tmp_path):
    data_dir = tmp_path / "data"
    pid_a, _ = T._seed_data(data_dir)
    srv = T._ServerRunner(data_dir)
    srv.start()
    return data_dir, pid_a, srv


def _wait(cond, timeout=8.0, step=0.05):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(step)
    return False


def _hover_tip(page, locator, offset=None, frac=None):
    """Déplace la souris sur la cible et retourne le code HEX annoncé par l'infobulle de la pipette."""
    box = page.locator(locator).first.bounding_box()
    assert box is not None, locator
    cx, cy = (box["x"] + box["width"] / 2, box["y"] + box["height"] / 2) if offset is None else (box["x"] + offset[0], box["y"] + offset[1])
    if frac is not None:
        cx, cy = box["x"] + box["width"] * frac[0], box["y"] + box["height"] * frac[1]
    for _ in range(60):
        page.mouse.move(cx, cy)
        page.mouse.move(cx + 1, cy + 1)
        if page.locator(".dm-pipette-tip").is_visible():
            return cx, cy, page.locator(".dm-pipette-tip__hex").inner_text()
        page.wait_for_timeout(50)
    raise AssertionError("Infobulle de la pipette jamais visible sur " + locator)


@pytest.mark.parametrize("browser_name", ["chromium", "firefox"])
def test_anomalie_a_annulation_pendant_enregistrement_puis_reactivation(tmp_path, browser_name):
    data_dir, pid_a, srv = _env(tmp_path)
    errors, held = [], []
    try:
        with T._browser_lock(), sync_playwright() as pw:
            browser = getattr(pw, browser_name).launch()
            page = browser.new_context(viewport={"width": 1366, "height": 820}).new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))

            def hold(route):
                if route.request.method == "POST":
                    held.append(route)       # la réponse du serveur est retenue : l'enregistrement est « en cours »
                else:
                    route.continue_()

            page.route("**/api/themes/pipette", hold)
            page.goto(f"http://127.0.0.1:{srv.port}/projets/{pid_a}", wait_until="networkidle")
            btn = page.get_by_role("button", name="Pipette de couleurs")
            undo = page.get_by_role("button", name="Annuler")

            # 1. prélèvement de la forme verte : l'enregistrement démarre mais sa réponse est retenue
            btn.click()
            expect(btn).to_have_attribute("aria-pressed", "true")
            _, _, hex1 = _hover_tip(page, '.dm-workspace-el[data-dm-element-id="el_shape"]')
            page.mouse.down(); page.mouse.up()
            assert _wait(lambda: len(held) == 1, timeout=25.0), "La requête d'enregistrement n'est jamais partie."
            # 2. l'utilisateur annule (Échap) PUIS réactive immédiatement la pipette
            page.keyboard.press("Escape")
            btn.click()
            expect(btn).to_have_attribute("aria-pressed", "true")
            # 3. la réponse de l'ancienne requête arrive : elle ne doit JAMAIS désactiver la nouvelle session
            held[0].continue_()
            assert _wait(lambda: hex1 in themes.lire(Settings(data_dir=data_dir)).get("pipette", [])), "La couleur dont l'enregistrement était lancé doit rester enregistrée."
            page.wait_for_timeout(400)
            expect(btn).to_have_attribute("aria-pressed", "true")
            expect(page.locator(".dm-workspace-slide")).to_have_class(re.compile(r"dm-workspace-slide--pipette"))
            assert page.locator(".dm-pipette-hint").count() == 1

            # 4. la nouvelle session est pleinement fonctionnelle : autre couleur (texte rouge), réponses retenues puis relâchées dans le désordre
            _, _, hex2 = _hover_tip(page, '.dm-workspace-el[data-dm-element-id="el_text"]', frac=(0.92, 0.88))
            page.mouse.down(); page.mouse.up()
            assert _wait(lambda: len(held) == 2)
            btn.click()                                                    # 3e session pendant l'enregistrement de la 2e
            _, _, hex3 = _hover_tip(page, '.dm-workspace-el[data-dm-element-id="el_img"]')
            page.mouse.down(); page.mouse.up()
            assert _wait(lambda: len(held) == 3)
            held[2].continue_(); held[1].continue_()                       # ordre inverse
            assert _wait(lambda: {hex1, hex2, hex3} <= set(themes.lire(Settings(data_dir=data_dir)).get("pipette", [])))
            page.wait_for_timeout(300)
            expect(btn).to_have_attribute("aria-pressed", "false")         # plus aucune session : chaque clic a terminé la sienne
            expect(undo).to_be_disabled()                                   # aucun objet modifié, aucune entrée d'historique
            assert len({hex1, hex2, hex3}) == 3
            browser.close()
    finally:
        srv.stop()
    assert errors == [], errors


@pytest.mark.parametrize("browser_name", ["chromium", "firefox"])
def test_anomalie_b_la_slide_change_avant_le_prelevement(tmp_path, browser_name):
    data_dir, pid_a, srv = _env(tmp_path)
    errors = []
    try:
        with T._browser_lock(), sync_playwright() as pw:
            browser = getattr(pw, browser_name).launch()
            ctx = browser.new_context(viewport={"width": 1366, "height": 820})
            ctx.add_init_script(COUNT_INIT)
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"http://127.0.0.1:{srv.port}/projets/{pid_a}", wait_until="networkidle")
            shape = '.dm-workspace-el[data-dm-element-id="el_shape"]'
            T._click_element_center(page, "el_shape")                       # forme verte sélectionnée : son remplissage sera changé pendant la pipette
            btn = page.get_by_role("button", name="Pipette de couleurs")
            undo = page.get_by_role("button", name="Annuler")
            btn.click()
            _, _, avant = _hover_tip(page, shape)
            assert T._hex_close(avant, "#12AB34"), avant

            # le contenu change PENDANT la session (remplissage violet #7030A0 par le ruban)
            page.get_by_role("button", name="Remplissage : choisir une couleur").click()
            page.locator('.dm-palette .dm-palette__sw[data-color="#7030A0"]').first.click()
            expect(undo).to_be_enabled()
            expect(btn).to_have_attribute("aria-pressed", "true")
            _, _, apres = _hover_tip(page, shape)
            assert T._hex_close(apres, "#7030A0"), f"représentation périmée : {apres} au lieu de #7030A0"

            # zoom réel 150 % pendant la session : la valeur effective est contrôlée, puis le prélèvement reste fidèle
            page.locator('select[aria-label="Niveau de zoom de la slide"]').select_option("1.5")
            page.wait_for_function("() => Math.abs(parseFloat(getComputedStyle(document.querySelector('.dm-workspace-slide')).getPropertyValue('--dm-workspace-scale')) - 1.5) < 0.001")
            assert abs(page.evaluate(SCALE_JS) - 1.5) < 0.001
            slide_w = page.locator(".dm-workspace-slide").bounding_box()["width"]
            _, _, z150 = _hover_tip(page, shape)
            assert T._hex_close(z150, "#7030A0"), z150
            page.mouse.down(); page.mouse.up()
            expect(btn).to_have_attribute("aria-pressed", "false")
            assert _wait(lambda: themes.lire(Settings(data_dir=data_dir)).get("pipette", []) == [z150])
            assert slide_w > 1400, slide_w          # 150 % effectif : la slide affichée est bien agrandie
            expect(undo).to_be_enabled()             # uniquement le changement volontaire de remplissage
            undo.click()
            expect(undo).to_be_disabled()            # une seule entrée d'historique : la pipette n'a rien appliqué
            browser.close()
    finally:
        srv.stop()
    assert errors == [], errors


@pytest.mark.parametrize("browser_name", ["chromium", "firefox"])
def test_prelevement_fidele_a_plusieurs_zooms_et_sans_recalcul_inutile(tmp_path, browser_name):
    data_dir, pid_a, srv = _env(tmp_path)
    errors = []
    try:
        with T._browser_lock(), sync_playwright() as pw:
            browser = getattr(pw, browser_name).launch()
            ctx = browser.new_context(viewport={"width": 1366, "height": 820})
            ctx.add_init_script(COUNT_INIT)
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"http://127.0.0.1:{srv.port}/projets/{pid_a}", wait_until="networkidle")
            zoom = page.locator('select[aria-label="Niveau de zoom de la slide"]')
            cibles = [('.dm-workspace-el[data-dm-element-id="el_shape"]', None, "#12AB34"),
                      ('.dm-workspace-el[data-dm-element-id="el_text"]', (0.92, 0.88), "#E63946"),
                      ('.dm-workspace-el[data-dm-element-id="el_img"]', None, "#3B82F6")]
            for niveau in ("0.75", "1", "1.5", "2"):
                zoom.select_option(niveau)
                page.wait_for_function("(z) => Math.abs(parseFloat(getComputedStyle(document.querySelector('.dm-workspace-slide')).getPropertyValue('--dm-workspace-scale')) - z) < 0.001", arg=float(niveau))
                assert abs(page.evaluate(SCALE_JS) - float(niveau)) < 0.001
                for loc, off, attendu in cibles:
                    page.locator(loc).first.scroll_into_view_if_needed()
                    btn = page.get_by_role("button", name="Pipette de couleurs")
                    if btn.get_attribute("aria-pressed") != "true":
                        btn.click()
                    _, _, mesure = _hover_tip(page, loc, frac=off)
                    assert T._hex_close(mesure, attendu), f"zoom {niveau} {loc} : {mesure} au lieu de {attendu}"
                page.keyboard.press("Escape")
                expect(page.get_by_role("button", name="Pipette de couleurs")).to_have_attribute("aria-pressed", "false")

            # pas de recalcul permanent : session inchangée = un seul rendu malgré de nombreux mouvements
            zoom.select_option("1")
            page.wait_for_function("() => Math.abs(parseFloat(getComputedStyle(document.querySelector('.dm-workspace-slide')).getPropertyValue('--dm-workspace-scale')) - 1) < 0.001")
            page.get_by_role("button", name="Pipette de couleurs").click()
            _hover_tip(page, cibles[0][0])
            n0 = page.evaluate("() => window.__rasters")
            box = page.locator(".dm-workspace-slide").bounding_box()
            for i in range(40):
                page.mouse.move(box["x"] + 40 + i * 9, box["y"] + 60 + (i % 7) * 20)
            assert page.evaluate("() => window.__rasters") == n0, "la représentation ne doit pas être reconstruite tant que la slide ne change pas"
            page.keyboard.press("Escape")
            browser.close()
    finally:
        srv.stop()
    assert errors == [], errors
