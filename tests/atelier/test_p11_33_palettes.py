"""P11-33 : gestion des palettes de couleurs personnalisées (Chromium + Firefox, serveur local isolé, données synthétiques)."""
from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

from config import Settings
from trame import themes
import test_p11_32_pipette as T

CAPTURES = Path(os.environ.get("TRAME_P11_33_CAPTURES", str(Path(__file__).resolve().parents[2] / "docs" / "verification" / "p11_33_captures")))
@pytest.fixture(autouse=True)
def _dataloader_injoignable(monkeypatch):
    """Sécurité : aucune requête vers un DataLoader réel (ni production ni local) ; le serveur de test pointe vers un port fermé."""
    monkeypatch.setenv("TRAME_DATALOADER_URL", "http://127.0.0.1:9/api")


TEXT_COLOR = "Couleur du texte : choisir une couleur"
FILL = "Remplissage : choisir une couleur"


def _project_digest(data_dir: Path) -> str:
    h = hashlib.sha256()
    for f in sorted((data_dir / "projets").rglob("*")):
        if f.is_file():
            h.update(f.relative_to(data_dir).as_posix().encode())
            h.update(f.read_bytes())
    return h.hexdigest()


def _open_menu(page, label=FILL):
    page.get_by_role("button", name=label).click()
    menu = page.locator(".dm-palette")
    expect(menu).to_be_visible()
    return menu


def _open_manager(page, menu):
    menu.get_by_role("button", name="Gérer les palettes de couleurs").click()
    dlg = page.locator(".dm-palmgr")
    expect(dlg).to_be_visible()
    return dlg


def _new_palette(dlg, name):
    dlg.get_by_role("button", name="Nouvelle palette").click()
    field = dlg.get_by_label("Nom de la palette")
    field.fill(name)
    return field


def _add_hex(dlg, value):
    dlg.get_by_label("Nouvelle couleur HEX").fill(value)
    dlg.get_by_role("button", name="Ajouter la couleur saisie").click()


def _server_cat(data_dir):
    return themes.lire(Settings(data_dir=data_dir))


@pytest.mark.parametrize("browser_name", ["chromium", "firefox"])
def test_p11_33_palettes_e2e(tmp_path, browser_name):
    data_dir = tmp_path / "data"
    pid_a, pid_b = T._seed_data(data_dir)
    s = Settings(data_dir=data_dir)
    for c in ("#12AB34", "#E63946", "#3B82F6"):
        themes.ajouter_pipette(s, c)
    CAPTURES.mkdir(parents=True, exist_ok=True)
    srv = T._ServerRunner(data_dir)
    srv.start()
    errors = []
    try:
        with T._browser_lock(), sync_playwright() as pw:
            browser = getattr(pw, browser_name).launch()
            ctx = browser.new_context(viewport={"width": 1366, "height": 820})
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"http://127.0.0.1:{srv.port}/projets/{pid_a}", wait_until="networkidle")
            T._click_element_center(page, "el_shape")
            undo = page.get_by_role("button", name="Annuler")
            redo = page.get_by_role("button", name="Rétablir")
            expect(undo).to_be_disabled()
            digest0 = _project_digest(data_dir)

            # --- 1. menu existant préservé + nouvelle zone (sélecteur compact, icône du gestionnaire en haut à droite)
            menu = _open_menu(page)
            expect(menu.locator(".dm-palette__none")).to_be_visible()
            expect(menu.locator(".dm-palette__title", has_text="Couleurs du thème")).to_be_visible()
            expect(menu.locator(".dm-palette__title", has_text="Couleurs standard")).to_be_visible()
            expect(menu.get_by_role("button", name="Autres couleurs…")).to_be_visible()
            expect(menu.locator(".dm-palette__select")).to_have_value("quick")
            expect(menu.locator(".dm-palette__themes .dm-palette__theme")).to_have_count(3)    # « Couleurs rapides » = les trois pastilles historiques
            assert menu.locator(".dm-palette__select option").all_inner_texts() == ["Couleurs rapides", "Pipette"]
            none_box, manage_box = menu.locator(".dm-palette__none").bounding_box(), menu.get_by_role("button", name="Gérer les palettes de couleurs").bounding_box()
            menu_box = menu.bounding_box()
            assert manage_box["x"] > none_box["x"] and abs(manage_box["y"] - none_box["y"]) < 12 and manage_box["x"] + manage_box["width"] > menu_box["x"] + menu_box["width"] - 16
            if browser_name == "chromium":
                page.screenshot(path=str(CAPTURES / "p11_33_menu_clair.png"))
            menu.locator(".dm-palette__select").select_option("pipette")
            expect(menu.locator(".dm-palette__rounds .dm-palette__sw")).to_have_count(3)
            expect(menu.locator(".dm-palette__themes")).to_be_hidden()

            # --- 2. gestionnaire : palette Pipette protégée
            dlg = _open_manager(page, menu)
            if browser_name == "chromium":
                page.screenshot(path=str(CAPTURES / "p11_33_gestionnaire_pipette_clair.png"))
            expect(dlg.locator(".dm-palmgr__item--active")).to_contain_text("Pipette")
            expect(dlg.get_by_label("Nom de la palette")).to_have_count(0)                  # non renommable
            expect(dlg.get_by_role("button", name="Supprimer la palette")).to_have_count(0)  # non supprimable

            # --- 3. création, renommage, ajouts HEX / Pipette, doublons et entrées invalides
            _new_palette(dlg, "Palette de travail")
            expect(dlg.locator(".dm-palmgr__item--active .dm-palmgr__pn")).to_have_text("Palette de travail")
            _add_hex(dlg, "00843c")
            expect(dlg.locator(".dm-palmgr__chip")).to_have_count(1)
            expect(dlg.locator('.dm-palmgr__chip[data-color="#00843C"]')).to_have_count(1)  # normalisé en #RRGGBB majuscule
            _add_hex(dlg, "#00843C")
            expect(dlg.locator(".dm-palmgr__err")).to_contain_text("déjà présente")
            _add_hex(dlg, "zzz")
            expect(dlg.locator(".dm-palmgr__err")).to_contain_text("code HEX")
            _add_hex(dlg, "#12345")
            expect(dlg.locator(".dm-palmgr__err")).to_contain_text("code HEX")
            dlg.get_by_label("Couleur de la palette Pipette à copier").select_option("#E63946")
            dlg.get_by_role("button", name="Ajouter la couleur de Pipette choisie").click()
            dlg.get_by_label("Couleur de la palette Pipette à copier").select_option("#E63946")
            dlg.get_by_role("button", name="Ajouter la couleur de Pipette choisie").click()
            expect(dlg.locator(".dm-palmgr__err")).to_contain_text("déjà présente")
            _add_hex(dlg, "#FFC000")
            expect(dlg.locator(".dm-palmgr__chip")).to_have_count(3)
            dlg.get_by_role("button", name="Retirer #FFC000").click()                       # suppression individuelle
            expect(dlg.locator(".dm-palmgr__chip")).to_have_count(2)
            _new_palette(dlg, "À jeter")
            _add_hex(dlg, "#000000")
            # nom réservé / vide / doublon refusés à l'enregistrement, rien n'est écrit
            rev0 = _server_cat(data_dir)["revision"]
            for mauvais in ("Pipette", "couleurs RAPIDES", "palette de travail", "   "):
                dlg.get_by_label("Nom de la palette").fill(mauvais)
                dlg.get_by_role("button", name="Enregistrer", exact=True).click()
                expect(dlg).to_be_visible()
                expect(dlg.locator(".dm-palmgr__err")).to_contain_text("renseigné")
            assert _server_cat(data_dir)["revision"] == rev0 and "customPalettes" not in _server_cat(data_dir)
            dlg.get_by_label("Nom de la palette").fill("À jeter")
            # retrait d'une couleur de la palette Pipette (brouillon)
            dlg.locator('.dm-palmgr__item[data-palette="pipette"]').click()
            dlg.get_by_role("button", name="Retirer #3B82F6").click()
            expect(dlg.locator(".dm-palmgr__chip")).to_have_count(2)

            # --- 4. Annuler : rien n'est enregistré (ni par le bouton, ni par Échap)
            dlg.get_by_role("button", name="Annuler", exact=True).click()
            expect(page.locator(".dm-palmgr")).to_have_count(0)
            assert _server_cat(data_dir)["revision"] == rev0 and "customPalettes" not in _server_cat(data_dir)
            dlg = _open_manager(page, menu)
            _new_palette(dlg, "Éphémère")
            page.keyboard.press("Escape")
            expect(page.locator(".dm-palmgr")).to_have_count(0)
            assert _server_cat(data_dir)["revision"] == rev0

            # --- 5. Enregistrer : création + suppression d'une palette dans la même session, retrait Pipette
            dlg = _open_manager(page, menu)
            _new_palette(dlg, "Palette de travail"); _add_hex(dlg, "#00843c")
            dlg.get_by_label("Couleur de la palette Pipette à copier").select_option("#E63946")
            dlg.get_by_role("button", name="Ajouter la couleur de Pipette choisie").click()
            _new_palette(dlg, "À jeter"); _add_hex(dlg, "#000000")
            dlg.get_by_role("button", name="Supprimer la palette").click()                   # confirmation en ligne, pas de boîte native
            dlg.get_by_role("button", name="Conserver").click()
            expect(dlg.locator(".dm-palmgr__item")).to_have_count(3)
            dlg.get_by_role("button", name="Supprimer la palette").click()
            dlg.get_by_role("button", name="Confirmer la suppression").click()
            expect(dlg.locator(".dm-palmgr__item")).to_have_count(2)
            dlg.locator('.dm-palmgr__item[data-palette="pipette"]').click()
            dlg.get_by_role("button", name="Retirer #3B82F6").click()
            dlg.locator(".dm-palmgr__item").nth(1).click()
            if browser_name == "chromium":
                page.screenshot(path=str(CAPTURES / "p11_33_gestionnaire_palette_clair.png"))
            dlg.get_by_role("button", name="Enregistrer", exact=True).click()
            expect(page.locator(".dm-palmgr")).to_have_count(0)
            cat = _server_cat(data_dir)
            assert cat["revision"] == rev0 + 1
            assert cat["customPalettes"] == [{"id": cat["customPalettes"][0]["id"], "name": "Palette de travail", "colors": ["#00843C", "#E63946"]}]
            assert cat["pipette"] == ["#12AB34", "#E63946"]
            assert _project_digest(data_dir) == digest0, "la gestion des palettes ne doit écrire dans aucune présentation"
            expect(undo).to_be_disabled(); expect(redo).to_be_disabled()                     # aucun effet sur l'historique Undo/Redo

            # --- 6. le menu affiche la palette modifiée ; application volontaire d'une couleur = Undo/Redo
            expect(menu.locator(".dm-palette__select")).to_have_value(cat["customPalettes"][0]["id"])
            expect(menu.locator(".dm-palette__select option")).to_have_text(["Couleurs rapides", "Pipette", "Palette de travail"])
            expect(menu.locator(".dm-palette__rounds .dm-palette__sw")).to_have_count(2)
            menu.locator('.dm-palette__rounds .dm-palette__sw[data-color="#00843C"]').click()
            expect(page.locator(".dm-palette")).to_have_count(0)
            expect(undo).to_be_enabled()
            shape_html = lambda: page.evaluate("() => document.querySelector('.dm-workspace-el[data-dm-element-id=\"el_shape\"]').outerHTML.toLowerCase()")
            assert "#00843c" in shape_html() or "rgb(0, 132, 60)" in shape_html()

            # --- 7. renommer / modifier / supprimer ne change JAMAIS les couleurs déjà appliquées
            page.get_by_role("button", name="Remplissage : choisir une couleur").click()
            menu = page.locator(".dm-palette")
            dlg = _open_manager(page, menu)
            dlg.get_by_label("Nom de la palette").fill("Charte 2027")
            dlg.get_by_role("button", name="Retirer #00843C").click()
            dlg.get_by_role("button", name="Enregistrer", exact=True).click()
            expect(page.locator(".dm-palmgr")).to_have_count(0)
            assert _server_cat(data_dir)["customPalettes"][0]["name"] == "Charte 2027"
            assert "#00843c" in shape_html() or "rgb(0, 132, 60)" in shape_html()
            dlg = _open_manager(page, menu)
            dlg.get_by_role("button", name="Supprimer la palette").click()
            dlg.get_by_role("button", name="Confirmer la suppression").click()
            dlg.get_by_role("button", name="Enregistrer", exact=True).click()
            expect(page.locator(".dm-palmgr")).to_have_count(0)
            assert _server_cat(data_dir)["customPalettes"] == []
            assert "#00843c" in shape_html() or "rgb(0, 132, 60)" in shape_html()
            expect(menu.locator(".dm-palette__select")).to_have_value("pipette")                # palette affichée supprimée : repli sur la palette Pipette (jamais une palette fantôme)
            page.keyboard.press("Escape")
            undo.click()                                                                       # l'Undo n'annule que l'application de couleur
            expect(undo).to_be_disabled()
            expect(redo).to_be_enabled()
            redo.click()
            expect(undo).to_be_enabled()
            undo.click()

            # --- 8. persistance : nouvelle palette, autre présentation, F5, autre navigateur (contexte vierge), redémarrage serveur
            menu = _open_menu(page)
            dlg = _open_manager(page, menu)
            _new_palette(dlg, "Persistante"); _add_hex(dlg, "#7030A0")
            dlg.get_by_role("button", name="Enregistrer", exact=True).click()
            persistante = _server_cat(data_dir)["customPalettes"][0]
            assert persistante["name"] == "Persistante" and persistante["colors"] == ["#7030A0"]
            page.goto(f"http://127.0.0.1:{srv.port}/projets/{pid_b}", wait_until="networkidle")
            T._click_element_center(page, "el_text")
            menu = _open_menu(page, TEXT_COLOR)
            menu.locator(".dm-palette__select").select_option(persistante["id"])
            expect(menu.locator(".dm-palette__rounds .dm-palette__sw")).to_have_count(1)
            page.reload(wait_until="networkidle")
            T._click_element_center(page, "el_text")
            menu = _open_menu(page, TEXT_COLOR)
            expect(menu.locator(".dm-palette__select")).to_have_value(persistante["id"])
            expect(menu.locator('.dm-palette__rounds .dm-palette__sw[data-color="#7030A0"]')).to_have_count(1)
            page.keyboard.press("Escape")

            # --- 9. conflit entre deux navigateurs : aucun écrasement silencieux
            ctx2 = browser.new_context(viewport={"width": 1366, "height": 820})
            p2 = ctx2.new_page()
            p2.on("pageerror", lambda e: errors.append(str(e)))
            p2.goto(f"http://127.0.0.1:{srv.port}/projets/{pid_a}", wait_until="networkidle")
            T._click_element_center(p2, "el_text")
            m2 = _open_menu(p2, TEXT_COLOR)
            expect(m2.locator(".dm-palette__select")).to_have_value("quick")                    # préférence d'affichage propre au navigateur
            m2.locator(".dm-palette__select").select_option(persistante["id"])
            expect(m2.locator(".dm-palette__rounds .dm-palette__sw")).to_have_count(1)           # palette commune vue depuis un autre navigateur
            d2 = _open_manager(p2, m2)
            menu = _open_menu(page, TEXT_COLOR)
            dlg = _open_manager(page, menu)
            _new_palette(dlg, "Navigateur 1"); _add_hex(dlg, "#111111")
            dlg.get_by_role("button", name="Enregistrer", exact=True).click()
            expect(page.locator(".dm-palmgr")).to_have_count(0)
            apres_nav1 = _server_cat(data_dir)
            _new_palette(d2, "Navigateur 2"); _add_hex(d2, "#222222")
            d2.get_by_role("button", name="Enregistrer", exact=True).click()
            expect(d2).to_be_visible()
            expect(d2.locator(".dm-palmgr__conflict")).to_contain_text("a changé")
            assert _server_cat(data_dir) == apres_nav1, "l'enregistrement en conflit a modifié le catalogue"
            d2.get_by_role("button", name="Annuler", exact=True).click()
            m2 = p2.locator(".dm-palette")
            d2 = _open_manager(p2, m2)
            names = d2.locator(".dm-palmgr__pn").all_inner_texts()
            assert "Navigateur 1" in names and "Persistante" in names and "Navigateur 2" not in names
            d2.get_by_role("button", name="Annuler", exact=True).click()
            ctx2.close()
            browser.close()

        # --- 10. redémarrage du serveur : tout est conservé
        final = _server_cat(data_dir)
        srv.stop()
        srv2 = T._ServerRunner(data_dir)
        srv2.start()
        try:
            with T._browser_lock(), sync_playwright() as pw:
                b3 = getattr(pw, browser_name).launch()
                p3 = b3.new_page(viewport={"width": 1366, "height": 820})
                p3.on("pageerror", lambda e: errors.append(str(e)))
                p3.goto(f"http://127.0.0.1:{srv2.port}/projets/{pid_b}", wait_until="networkidle")
                T._click_element_center(p3, "el_text")
                m3 = _open_menu(p3, TEXT_COLOR)
                assert m3.locator(".dm-palette__select option").all_inner_texts() == ["Couleurs rapides", "Pipette"] + [p["name"] for p in final["customPalettes"]]
                m3.locator(".dm-palette__select").select_option("pipette")
                expect(m3.locator(".dm-palette__rounds .dm-palette__sw")).to_have_count(len(final["pipette"]))
                # mode sombre : menu et gestionnaire lisibles (captures)
                p3.keyboard.press("Escape")
                p3.evaluate("() => document.documentElement.setAttribute('data-theme', 'dark')")   # même effet que le bouton « Basculer le thème » (masqué dans le Workspace)
                assert p3.evaluate("() => document.documentElement.getAttribute('data-theme')") == "dark"
                m3 = _open_menu(p3, TEXT_COLOR)
                m3.locator(".dm-palette__select").select_option("pipette")
                if browser_name == "chromium":
                    p3.screenshot(path=str(CAPTURES / "p11_33_menu_sombre.png"))
                d3 = _open_manager(p3, m3)
                p3.wait_for_timeout(500)                                        # fin de l'animation d'ouverture avant la capture
                bg = p3.evaluate("() => getComputedStyle(document.querySelector('.dm-palmgr')).backgroundColor")
                assert bg != "rgb(255, 255, 255)", bg                          # le gestionnaire suit le mode sombre
                if browser_name == "chromium":
                    p3.screenshot(path=str(CAPTURES / "p11_33_gestionnaire_sombre.png"))
                d3.get_by_role("button", name="Annuler", exact=True).click()
                b3.close()
        finally:
            srv2.stop()
    finally:
        srv.stop()
    assert errors == [], f"Erreurs JS ({browser_name}) : {errors}"
