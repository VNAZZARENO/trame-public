"""P10-11 — interface du menu Axes : résolutions (1920×1080, 1440×900, 1366×768, écran étroit), thèmes clair / sombre,
fermeture (Échap, clic extérieur), changement de graphique ; mesures hauteur / largeur / surface de slide masquée."""
import json
import os
from pathlib import Path

import pytest
from playwright.sync_api import expect

from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_p10_11_menu_axes import MENU, ouvrir_menu, cap

TAILLES = [(1920, 1080), (1440, 900), (1366, 768), (820, 700)]
MESURES = {}


def mesurer(page):
    return page.evaluate("""() => { const m = document.querySelector('.dm-workspace-menu--axes:not([inert])'), b = m.getBoundingClientRect(),
      s = document.querySelector('.dm-workspace-slide').getBoundingClientRect();
      const ov = Math.max(0, Math.min(b.right, s.right) - Math.max(b.left, s.left)) * Math.max(0, Math.min(b.bottom, s.bottom) - Math.max(b.top, s.top));
      const cs = getComputedStyle(m);
      return {w: Math.round(b.width), h: Math.round(b.height), x: Math.round(b.x), y: Math.round(b.y), vw: innerWidth, vh: innerHeight,
              slideMasquee: Math.round(ov / (s.width * s.height) * 1000) / 10, fond: cs.backgroundColor, scrollH: m.scrollHeight, clientH: m.clientHeight}; }""")


@pytest.mark.parametrize("w,h", TAILLES)
@pytest.mark.parametrize("theme", ["clair", "sombre"])
def test_menu_dans_la_fenetre_clair_sombre(ws, w, h, theme):  # noqa: F811
    page, pid = ws()
    page.set_viewport_size({"width": w, "height": h})
    page.emulate_media(color_scheme="dark" if theme == "sombre" else "light")
    page.evaluate("t => document.documentElement.setAttribute('data-theme', t)", "dark" if theme == "sombre" else "light")
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-courbe']")
    ouvrir_menu(page, "el-courbe")
    m = mesurer(page)
    MESURES[f"{w}x{h}-{theme}"] = m
    assert m["x"] >= 0 and m["y"] >= 0 and m["x"] + m["w"] <= m["vw"] + 1 and m["y"] + m["h"] <= m["vh"] + 1, m   # jamais coupé
    # contenu atteignable : tout tient, ou le menu défile (scrollH > clientH avec overflow auto)
    assert m["scrollH"] <= m["clientH"] + 2 or page.evaluate("() => getComputedStyle(document.querySelector('.dm-workspace-menu--axes:not([inert])')).overflowY") in ("auto", "scroll")
    r, g, b = [int(v) for v in m["fond"].replace("rgba(", "").replace("rgb(", "").replace(")", "").split(",")[:3]]
    lum = (r * 299 + g * 587 + b * 114) / 1000
    assert (lum < 110) if theme == "sombre" else (lum > 150), (theme, m["fond"])
    cap(page, f"P10-11_menu_{w}x{h}_{theme}")
    if os.environ.get("TRAME_P10_PREUVES") and len(MESURES) == len(TAILLES) * 2:
        Path(os.environ["TRAME_P10_PREUVES"], "MESURES_ERGONOMIE_MENU_AXES.json").write_text(json.dumps(MESURES, indent=1), encoding="utf-8")


def test_fermeture_echap_clic_exterieur_et_changement_de_graphique(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-nuage']")
    ouvrir_menu(page, "el-courbe")
    page.keyboard.press("Escape")
    expect(page.locator(MENU)).to_have_count(0)
    ouvrir_menu(page, "el-courbe")
    box = page.locator(".dm-workspace-canvas").bounding_box()
    page.mouse.click(box["x"] + box["width"] - 8, box["y"] + box["height"] - 8)           # clic extérieur (coin opposé au menu)
    expect(page.locator(MENU)).to_have_count(0)
    # changement de graphique : le menu rouvert décrit le graphique sélectionné (nuage = nombres, courbe = dates)
    ouvrir_menu(page, "el-courbe")
    assert page.locator(f"{MENU} .dm-axesmenu__badge").inner_text() == "Dates"
    page.keyboard.press("Escape")
    ouvrir_menu(page, "el-nuage")
    assert page.locator(f"{MENU} .dm-axesmenu__badge").inner_text() == "Nombres"
    page.keyboard.press("Escape")
    # la sidebar Personnaliser reste intacte : onglet Axes de l'Y, Format des valeurs, Quadrillage toujours présents
    page.locator(".dm-workspace-slide [data-dm-element-id='el-courbe']").click()
    page.locator(".dm-workspace-slide [data-dm-element-id='el-courbe']").dblclick(position={"x": 5, "y": 5})
