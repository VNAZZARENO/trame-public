"""P10-01 — menus graphiques compacts : MESURES dans le vrai Workspace (banc synthétique, serveur isolé) des menus du ruban
« Création de graphique » (Axes X, Axes Y, Quadrillage, Étiquettes : options) à 1920×1080, 1440×900, 1280×720 et 1024×768 :
largeur, hauteur, colonnes effectives, défilement interne, surface de slide masquée, menu entièrement dans la fenêtre."""
import json
import os
from pathlib import Path

import pytest
from playwright.sync_api import expect

from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401

TAILLES = [(1920, 1080), (1440, 900), (1280, 720), (1024, 768)]
DOSSIER = os.environ.get("TRAME_P10_PREUVES")
EID = "el-courbe"
MENU = ".dm-workspace-menu:not([inert]):not(.dm-anim-sortie)"
MESURES = {}

MESURE_JS = """sel => { const m = [...document.querySelectorAll(sel)].pop(), b = m.getBoundingClientRect(),
  s = document.querySelector('.dm-workspace-slide').getBoundingClientRect();
  const ov = Math.max(0, Math.min(b.right, s.right) - Math.max(b.left, s.left)) * Math.max(0, Math.min(b.bottom, s.bottom) - Math.max(b.top, s.top));
  const cols = [...m.querySelectorAll('.dm-axesmenu__cols:not([hidden]) > .dm-axesmenu__col, .dm-workspace-labels-menu > *')].filter(c => c.offsetParent);
  const xs = new Set(cols.map(c => Math.round(c.getBoundingClientRect().left)));
  return {w: Math.round(b.width), h: Math.round(b.height), x: Math.round(b.x), y: Math.round(b.y), vw: innerWidth, vh: innerHeight,
          colonnes: xs.size, blocs: cols.length, scrollH: m.scrollHeight, clientH: m.clientHeight, defile: m.scrollHeight > m.clientHeight + 2,
          slideMasquee: Math.round(ov / (s.width * s.height) * 1000) / 10, slideH: Math.round(s.height)}; }"""


def cap(page, nom):
    if DOSSIER:
        d = Path(DOSSIER) / "captures"
        d.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(d / f"{nom}.png"), animations="disabled")


def ouvrir(page, bouton, onglet_ruban="Création de graphique"):
    page.keyboard.press("Escape")
    page.locator(f".dm-workspace-slide [data-dm-element-id='{EID}']").click()
    page.locator(".dm-workspace-ribbon").get_by_role("tab", name=onglet_ruban, exact=True).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name=bouton, exact=True).click()
    expect(page.locator(MENU).last).to_be_visible()
    page.wait_for_timeout(250)   # fin de l'animation d'entrée


def mesurer(page):
    return page.evaluate(MESURE_JS, MENU)


@pytest.mark.parametrize("w,h", TAILLES)
def test_mesures_menus_graphiques(ws, w, h):  # noqa: F811
    page, pid = ws()
    page.set_viewport_size({"width": w, "height": h})
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{EID}']")
    res = {}
    for nom, bouton, onglet, ruban in (("axes_x", "Axes", None, "Création de graphique"), ("axes_y", "Axes", "y", "Création de graphique"),
                                       ("quadrillage", "Quadrillage", None, "Création de graphique"), ("etiquettes", "Étiquettes : options", None, "Format")):
        ouvrir(page, bouton, ruban)
        if onglet:
            page.locator(f"{MENU} [data-dm-ax-tab='{onglet}']").click()
            page.wait_for_timeout(150)
        m = res[nom] = mesurer(page)
        cap(page, f"{os.environ.get('P10_01_ETAT', 'etat')}_{nom}_{w}x{h}")
        assert m["x"] >= 0 and m["y"] >= 0 and m["x"] + m["w"] <= m["vw"] + 1 and m["y"] + m["h"] <= m["vh"] + 1, (nom, m)   # jamais hors fenêtre
        page.keyboard.press("Escape")
        expect(page.locator(MENU)).to_have_count(0)                                                                        # fermeture clavier
    MESURES[f"{w}x{h}"] = res
    print("MESURES", w, h, json.dumps(res))
    if DOSSIER:
        Path(DOSSIER).mkdir(parents=True, exist_ok=True)
        Path(DOSSIER, f"MESURES_P10_01_{os.environ.get('P10_01_ETAT', 'etat')}.json").write_text(json.dumps(MESURES, indent=1), encoding="utf-8")


# --- P10-01 : fonctionnement réel des commandes DÉPLACÉES du menu Quadrillage (colonne Apparence sur deux sous-colonnes) ---------------
from test_p10_13_quadrillage import ouvrir as ouvrir_quadrillage, ctl, couleur, fermer, lignes, de, modele, GM  # noqa: E402

DISPOSITION_JS = """sel => { const m = document.querySelector(sel), r = q => m.querySelector(q).closest('.dm-axesmenu__field, .dm-gridmenu__pair').getBoundingClientRect();
  const b = m.getBoundingClientRect();
  return {cible: r('[data-dm-grid=target]').left, type: r('.dm-gridmenu__dashes').left, couleur: r('.dm-gridmenu__swatches').left,
          perso: r('[data-dm-grid=color-hex]').left, epaisseur: r('[data-dm-grid=width]').left, intensite: r('[data-dm-grid=intensity]').left,
          dedans: b.left >= 0 && b.top >= 0 && b.right <= innerWidth + 1 && b.bottom <= innerHeight + 1, h: Math.round(b.height)}; }"""


@pytest.mark.parametrize("w,h", [(1280, 720), (1024, 768)])
def test_commandes_deplacees_quadrillage_undo_redo_f5(ws, w, h):  # noqa: F811
    page, pid = ws()
    page.set_viewport_size({"width": w, "height": h})
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{EID}'] svg")
    _, axes0 = modele(page, pid)                                                                       # contenu, axes, séries, liaisons
    ouvrir_quadrillage(page)
    d = page.evaluate(DISPOSITION_JS, GM)
    assert d["dedans"] and d["h"] < 300, d
    assert d["cible"] == d["type"] == d["couleur"] < d["perso"] == d["epaisseur"] == d["intensite"], d   # deux sous-colonnes équilibrées
    ctl(page, "target").select_option("horizontal")                                                    # Appliquer à : horizontal seulement
    ctl(page, "dash-dash").click()
    couleur(page, "#2F6FD0")                                                                           # palettes unifiées V107 : palette TRAME commune
    g = lignes(page)
    assert de(g, "value") and all(l["dash"] not in ("", "none") and l["stroke"] == "rgb(47, 111, 208)" for l in de(g, "value"))   # modification immédiate
    ctl(page, "width").select_option("1.5")
    ctl(page, "intensity").select_option("medium")
    ctl(page, "color-hex").fill("#1F9A87"); ctl(page, "color-hex").press("Enter")
    expect(ctl(page, "color-hex")).to_have_value("#1F9A87")
    v = de(lignes(page), "value")
    assert v and all(l["stroke"] == "rgb(31, 154, 135)" for l in v), v
    cap(page, f"apres_V105_quadrillage_commandes_{w}x{h}")
    fermer(page)
    s, axes = modele(page, pid)
    assert s["gridlines"]["value"] == {"dash": "dash", "color": "#1F9A87", "widthPt": 1.5, "intensity": "medium"}, s["gridlines"]
    assert "category" not in s["gridlines"] or not {"dash", "color", "widthPt", "intensity"} & set(s["gridlines"]["category"]), s["gridlines"]   # vertical intact
    assert axes == axes0                                                                               # données, axes, séries, liaisons intacts
    page.keyboard.press("Control+z")                                                                   # Undo : couleur HEX annulée
    assert modele(page, pid)[0]["gridlines"]["value"]["color"] == "#2F6FD0"
    page.keyboard.press("Control+y")
    s2, _ = modele(page, pid)
    assert s2["gridlines"] == s["gridlines"]
    page.reload()                                                                                      # F5
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{EID}'] svg")
    s3, axes3 = modele(page, pid)
    assert s3["gridlines"] == s["gridlines"] and axes3 == axes0
    ouvrir_quadrillage(page)
    assert ctl(page, "target").input_value() == "both" and ctl(page, "color-hex").input_value() == ""          # P10-13 : « Les deux », couleurs différentes
    ctl(page, "target").select_option("horizontal")
    assert ctl(page, "color-hex").input_value() == "#1F9A87" and ctl(page, "width").input_value() == "1.5" and ctl(page, "intensity").input_value() == "medium"
    ctl(page, "color-hex").focus(); page.keyboard.press("Tab")                                        # clavier : ordre de tabulation dans le menu
    assert page.evaluate("sel => document.querySelector(sel).contains(document.activeElement)", GM)
    fermer(page)


def test_repli_fenetre_etroite_dans_la_fenetre(ws):  # noqa: F811
    page, pid = ws()
    page.set_viewport_size({"width": 880, "height": 700})                                              # sous 901 px : disposition P10-13 conservée
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{EID}'] svg")
    ouvrir_quadrillage(page)
    d = page.evaluate(DISPOSITION_JS, GM)
    assert d["dedans"] and d["cible"] == d["perso"], d                                                 # une seule sous-colonne : aucune coupure
    cap(page, "apres_V105_quadrillage_880x700")
    fermer(page)
