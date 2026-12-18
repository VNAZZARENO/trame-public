"""P11-32 : campagne navigateur Pipette de couleurs (Chromium + Firefox, serveur local isolé, données synthétiques)."""
from __future__ import annotations

import base64
import io
import json
import os
import re
import socket
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import pytest
import uvicorn
from PIL import Image
from playwright.sync_api import expect, sync_playwright

from config import Settings
from trame import fichiers, projets, themes
from trame_api import creer_app

@pytest.fixture(autouse=True)
def _dataloader_injoignable(monkeypatch):
    """Sécurité : aucune requête vers un DataLoader réel (ni production ni local) ; le serveur de test pointe vers un port fermé."""
    monkeypatch.setenv("TRAME_DATALOADER_URL", "http://127.0.0.1:9/api")


LOCK_PATH = Path(os.environ.get("TRAME_VERROU_NAVIGATEUR", r"C:\dev\TRAME-campagne-navigateur.lock"))  # verrou navigateur partagé ; défaut inchangé
CAPTURES_DIR = Path(os.environ.get("TRAME_P11_32_CAPTURES", str(Path(__file__).resolve().parents[2] / "docs" / "verification" / "p11_32_captures")))


@contextmanager
def _browser_lock(timeout_s: float = 60.0):
    deadline = time.monotonic() + timeout_s
    fd = None
    while True:
        try:
            fd = os.open(str(LOCK_PATH), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, f"pid={os.getpid()} task=p11-32\n".encode("utf-8"))
            os.close(fd)
            break
        except FileExistsError:
            if time.monotonic() >= deadline:
                raise TimeoutError(f"Verrou navigateur occupé : {LOCK_PATH}")
            time.sleep(0.5)
    try:
        yield
    finally:
        try:
            LOCK_PATH.unlink()
        except FileNotFoundError:
            pass


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _png_data_url(rgb: tuple[int, int, int]) -> str:
    img = Image.new("RGBA", (64, 64), (*rgb, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def _synthetic_project(name: str, img_url: str, master_url: str) -> dict:
    p = projets.vierge(name)
    p["slides"][0]["background"] = "#FFFFFF"
    p["slides"][0]["elements"] = [
                    # Élément de masque / arrière-plan image
                    {
                        "elementId": "el_master",
                        "kind": "image",
                        "name": "MasqueFond",
                        "description": None,
                        "layout": {"x": 0.02, "y": 0.02, "width": 0.12, "height": 0.14, "rotation": 0},
                        "locked": True,
                        "detection": {"detected": False, "origin": "user-inserted"},
                        "bindings": [],
                        "content": {"src": master_url, "alt": "Fond masque"},
                        "style": {},
                    },
                    # Forme verte connue #12AB34
                    {
                        "elementId": "el_shape",
                        "kind": "shape",
                        "name": "FormeVerte",
                        "description": None,
                        "layout": {"x": 0.18, "y": 0.05, "width": 0.22, "height": 0.20, "rotation": 0},
                        "locked": False,
                        "detection": {"detected": False, "origin": "user-inserted"},
                        "bindings": [],
                        "content": {"shapeType": "rect"},
                        "style": {"fill": "#12AB34", "stroke": "#12AB34", "strokeWidthPt": 1},
                    },
                    # Texte fond rouge connu #E63946
                    {
                        "elementId": "el_text",
                        "kind": "text",
                        "name": "TexteRouge",
                        "description": None,
                        "layout": {"x": 0.44, "y": 0.05, "width": 0.22, "height": 0.20, "rotation": 0},
                        "locked": False,
                        "detection": {"detected": False, "origin": "user-inserted"},
                        "bindings": [],
                        "content": {"text": "Test", "paragraphs": [{"runs": [{"text": "Test", "style": {"color": "#FFFFFF", "fontSizePt": 14}}], "level": 0, "list": None}]},
                        "style": {"background": "#E63946", "fontSizePt": 14, "color": "#FFFFFF"},
                    },
                    # Image bleue connue #3B82F6
                    {
                        "elementId": "el_img",
                        "kind": "image",
                        "name": "ImageBleue",
                        "description": None,
                        "layout": {"x": 0.70, "y": 0.05, "width": 0.22, "height": 0.20, "rotation": 0},
                        "locked": False,
                        "detection": {"detected": False, "origin": "user-inserted"},
                        "bindings": [],
                        "content": {"src": img_url, "alt": "Bleu"},
                        "style": {},
                    },
                    # Tableau cellule teal #2A9D8F
                    {
                        "elementId": "el_table",
                        "kind": "table",
                        "name": "TableauTeal",
                        "description": None,
                        "layout": {"x": 0.05, "y": 0.32, "width": 0.40, "height": 0.25, "rotation": 0},
                        "locked": False,
                        "detection": {"detected": False, "origin": "user-inserted"},
                        "bindings": [],
                        "content": {
                            "columns": [{"columnKey": "c1", "header": "Col"}],
                            "rows": [{"rowKey": "r1", "cells": {"c1": {"value": ""}}}],
                        },
                        "style": {"fontSizePt": 12, "showHeader": False, "bodyBackground": "#2A9D8F"},
                    },
                    # Graphique camembert orange #F4A261
                    {
                        "elementId": "el_chart",
                        "kind": "chart",
                        "name": "GrapheOrange",
                        "description": None,
                        "layout": {"x": 0.50, "y": 0.32, "width": 0.42, "height": 0.35, "rotation": 0},
                        "locked": False,
                        "detection": {"detected": False, "origin": "user-inserted"},
                        "bindings": [{"bindingId": "b_c1", "role": "cell", "label": "Part A", "seriesId": None, "universeId": None}],
                        "content": {
                            "chartType": "pie",
                            "xKind": "category",
                            "series": [],
                            "slices": [{"sliceKey": "p1", "label": "Part A", "value": 100, "bindingId": "b_c1"}],
                        },
                        "style": {
                            "title": "G",
                            "showTitle": False,
                            "showLegend": False,
                            "showGridlines": False,
                            "sliceStyles": {"p1": {"color": "#F4A261"}},
                            "pie": {"startAngleDeg": 0, "holeRatio": 0, "sort": "none"},
                        },
                    },
                    # Graphique zone de traçage semi-transparente (#FF0000 à 50% sur #FFFFFF => #FF8080)
                    {
                        "elementId": "el_alpha",
                        "kind": "chart",
                        "name": "GrapheAlpha",
                        "description": None,
                        "layout": {"x": 0.05, "y": 0.65, "width": 0.25, "height": 0.22, "rotation": 0},
                        "locked": False,
                        "detection": {"detected": False, "origin": "user-inserted"},
                        "bindings": [{"bindingId": "b_a1", "role": "cell", "label": "A", "seriesId": None, "universeId": None}],
                        "content": {
                            "chartType": "pie",
                            "xKind": "category",
                            "series": [],
                            "slices": [{"sliceKey": "p1", "label": "A", "value": 100, "bindingId": "b_a1"}],
                        },
                        "style": {
                            "title": "A",
                            "showTitle": False,
                            "showLegend": False,
                            "showGridlines": False,
                            "background": "#FF0000",
                            "backgroundOpacity": 0.5,
                            "sliceStyles": {"p1": {"color": "#FF0000"}},
                            "pie": {"startAngleDeg": 0, "holeRatio": 0, "sort": "none"},
                        },
                    },
    ]
    return p


def _seed_data(data_dir: Path) -> tuple[str, str]:
    data_dir.mkdir(parents=True, exist_ok=True)
    s = Settings(data_dir=data_dir)
    img_url = _png_data_url((0x3B, 0x82, 0xF6))
    master_url = _png_data_url((0x6D, 0x28, 0xD9))
    a = projets.creer(s, _synthetic_project("Synthèse Pipette A", img_url, master_url), "test")
    b = projets.creer(s, _synthetic_project("Synthèse Pipette B", img_url, master_url), "test")
    return a["projectId"], b["projectId"]


def copy_proj(p: dict, pid: str, title: str) -> dict:
    c = json.loads(json.dumps(p))
    c["projectId"] = pid
    c["title"] = title
    return c


class _ServerRunner:
    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.port = _free_port()
        self.server = None
        self.thread = None

    def start(self):
        app = creer_app(Settings(data_dir=self.data_dir))
        cfg = uvicorn.Config(app, host="127.0.0.1", port=self.port, log_level="warning")
        self.server = uvicorn.Server(cfg)
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.thread.start()
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", self.port), timeout=0.2):
                    return
            except OSError:
                time.sleep(0.05)
        raise RuntimeError("Serveur local TRAME non démarré.")

    def stop(self):
        if self.server:
            self.server.should_exit = True
        if self.thread:
            self.thread.join(timeout=5.0)


def _click_element_center(page, eid: str):
    box = page.locator(f'.dm-workspace-el[data-dm-element-id="{eid}"]').bounding_box()
    assert box is not None, f"Élément absent : {eid}"
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)


def _pick_at(page, locator_str: str, offset: tuple[float, float] | None = None):
    btn = page.get_by_role("button", name="Pipette de couleurs")
    btn.click()
    expect(btn).to_have_attribute("aria-pressed", "true")
    expect(page.locator(".dm-workspace-slide")).to_have_class(re.compile(r"dm-workspace-slide--pipette"))
    box = page.locator(locator_str).first.bounding_box()
    assert box is not None, f"Cible introuvable : {locator_str}"
    if offset is None:
        cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    else:
        cx, cy = box["x"] + offset[0], box["y"] + offset[1]
    for _ in range(25):
        page.mouse.move(cx, cy)
        if page.locator(".dm-pipette-tip").is_visible():
            break
        page.wait_for_timeout(40)
    page.mouse.click(cx, cy)
    expect(btn).to_have_attribute("aria-pressed", "false")


def _pick_on_element(page, eid: str, offset: tuple[float, float] | None = None):
    _pick_at(page, f'.dm-workspace-el[data-dm-element-id="{eid}"]', offset=offset)


def _hex_close(actual: str, expected: str, tol: int = 3) -> bool:
    a = tuple(int(actual[i : i + 2], 16) for i in (1, 3, 5))
    e = tuple(int(expected[i : i + 2], 16) for i in (1, 3, 5))
    return all(abs(x - y) <= tol for x, y in zip(a, e))


@pytest.mark.parametrize("browser_name", ["chromium", "firefox"])
def test_p11_32_pipette_e2e(tmp_path, browser_name):
    data_dir = tmp_path / "data"
    pid_a, pid_b = _seed_data(data_dir)
    CAPTURES_DIR.mkdir(parents=True, exist_ok=True)
    srv = _ServerRunner(data_dir)
    srv.start()
    errors = []
    try:
        with _browser_lock(), sync_playwright() as pw:
            browser = getattr(pw, browser_name).launch()
            ctx = browser.new_context(viewport={"width": 1366, "height": 820})
            page = ctx.new_page()
            page.on("pageerror", lambda err: errors.append(str(err)))
            page.goto(f"http://127.0.0.1:{srv.port}/projets/{pid_a}", wait_until="networkidle")
            expect(page.locator(".dm-workspace-slide")).to_be_visible()

            # 1. Sélectionner la forme verte avant de prélever (vérifie absence de capture du contour de sélection et zéro mutation)
            _click_element_center(page, "el_shape")
            expect(page.locator('.dm-workspace-el[data-dm-element-id="el_shape"]')).to_have_class(re.compile(r"dm-workspace-el--selected"))
            undo_btn = page.get_by_role("button", name="Annuler")
            expect(undo_btn).to_be_disabled()

            # 2. Annulation par second clic puis par Échap
            pip_btn = page.get_by_role("button", name="Pipette de couleurs")
            pip_btn.click()
            expect(pip_btn).to_have_attribute("aria-pressed", "true")
            pip_btn.click()
            expect(pip_btn).to_have_attribute("aria-pressed", "false")

            pip_btn.click()
            expect(pip_btn).to_have_attribute("aria-pressed", "true")
            page.keyboard.press("Escape")
            expect(pip_btn).to_have_attribute("aria-pressed", "false")

            # 3. Prélèvement sur forme, texte, image, masque, tableau, graphique, alpha
            _pick_on_element(page, "el_shape")
            _pick_on_element(page, "el_text")
            _pick_on_element(page, "el_img")
            _pick_on_element(page, "el_master")
            _pick_at(page, '.dm-workspace-el[data-dm-element-id="el_table"] td', offset=(8, 8))
            _pick_on_element(page, "el_chart")
            _pick_on_element(page, "el_alpha", offset=(10, 10))
            # Doublon sur el_shape
            _pick_on_element(page, "el_shape")

            # Vérifier que Undo reste désactivé (aucune mutation de la présentation)
            expect(undo_btn).to_be_disabled()

            # Vérifier les couleurs enregistrées côté serveur
            cat = themes.lire(Settings(data_dir=data_dir))
            pip_colors = cat.get("pipette", [])
            assert len(pip_colors) == 7, pip_colors
            assert any(_hex_close(c, "#12AB34") for c in pip_colors), pip_colors
            assert any(_hex_close(c, "#E63946") for c in pip_colors), pip_colors
            assert any(_hex_close(c, "#3B82F6") for c in pip_colors), pip_colors
            assert any(_hex_close(c, "#6D28D9") for c in pip_colors), pip_colors
            assert any(_hex_close(c, "#2A9D8F") for c in pip_colors), pip_colors
            assert any(_hex_close(c, "#F4A261") for c in pip_colors), pip_colors
            assert any(_hex_close(c, "#FF8080", tol=4) for c in pip_colors), pip_colors

            # 4. Zoom 150 % puis prélèvement sur el_shape (déjà mémorisée)
            # P11-33 : le zoom effectif est contrôlé (le test V220 sautait cette étape si le bouton était introuvable)
            page.locator('select[aria-label="Niveau de zoom de la slide"]').select_option("1.5")
            page.wait_for_function("() => Math.abs(parseFloat(getComputedStyle(document.querySelector('.dm-workspace-slide')).getPropertyValue('--dm-workspace-scale')) - 1.5) < 0.001")
            _pick_on_element(page, "el_shape")
            assert len(themes.lire(Settings(data_dir=data_dir)).get("pipette", [])) == 7
            page.locator('select[aria-label="Niveau de zoom de la slide"]').select_option("1")

            # 5. Sélectionner un texte et ouvrir le menu Couleur du texte -> palette Pipette + capture
            _click_element_center(page, "el_text")
            page.get_by_role("button", name="Couleur du texte : choisir une couleur").click()
            pal = page.locator(".dm-palette")
            expect(pal).to_be_visible()
            # la palette Pipette est automatiquement sélectionnée après un prélèvement (P11-33 : sélecteur + pastilles rondes)
            expect(pal.locator(".dm-palette__select")).to_have_value("pipette")
            expect(pal.locator(".dm-palette__rounds .dm-palette__sw")).to_have_count(7)
            if browser_name == "chromium":
                page.screenshot(path=str(CAPTURES_DIR / "p11_32_menu_palette_pipette_light.png"))

            # Appliquer une couleur de la palette Pipette au texte sélectionné -> Undo/Redo actif !
            pal.locator(".dm-palette__rounds .dm-palette__sw").first.click()
            expect(undo_btn).to_be_enabled()
            undo_btn.click()

            # 6. Mode sombre
            if True:   # P11-33 : l'ancien sélecteur (« Thème » avec majuscule) ne trouvait aucun bouton : l'étape était sautée ; le bouton est masqué dans le Workspace, on pose l'attribut comme lui
                page.evaluate("() => document.documentElement.setAttribute('data-theme', 'dark')")
                assert page.evaluate("() => document.documentElement.getAttribute('data-theme')") == "dark"
                page.get_by_role("button", name="Couleur du texte : choisir une couleur").click()
                expect(page.locator(".dm-palette__rounds")).to_be_visible()
                if browser_name == "chromium":
                    page.screenshot(path=str(CAPTURES_DIR / "p11_32_menu_palette_pipette_dark.png"))
                page.keyboard.press("Escape")

            # 7. Persistance entre présentations et après redémarrage du serveur
            page.goto(f"http://127.0.0.1:{srv.port}/projets/{pid_b}", wait_until="networkidle")
            _click_element_center(page, "el_text")
            page.get_by_role("button", name="Couleur du texte : choisir une couleur").click()
            expect(page.locator(".dm-palette__rounds .dm-palette__sw")).to_have_count(7)
            browser.close()

        # Redémarrage du serveur sur le même data_dir
        srv.stop()
        srv2 = _ServerRunner(data_dir)
        srv2.start()
        try:
            with _browser_lock(), sync_playwright() as pw:
                browser2 = getattr(pw, browser_name).launch()
                p2 = browser2.new_page(viewport={"width": 1366, "height": 820})
                p2.goto(f"http://127.0.0.1:{srv2.port}/projets/{pid_b}", wait_until="networkidle")
                _click_element_center(p2, "el_text")
                p2.get_by_role("button", name="Couleur du texte : choisir une couleur").click()
                p2.locator(".dm-palette__select").select_option("pipette")
                expect(p2.locator(".dm-palette__rounds .dm-palette__sw")).to_have_count(7)
                browser2.close()
        finally:
            srv2.stop()
    finally:
        srv.stop()

    assert errors == [], f"Erreurs JS ({browser_name}) : {errors}"
