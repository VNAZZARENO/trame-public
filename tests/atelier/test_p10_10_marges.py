"""P10-10 — bouton Marges (ruban Format › Réglages) conforme au POC « Ruban Format · Marges » : préréglages Auto / Compactes (6 pt) / Larges (28 pt) /
Perso. (4 côtés 0-60 pt), aperçu immédiat sans entrée d'historique, Appliquer = une opération, Échap / clic extérieur = annulation, Réinitialiser = Auto.
Cadre extérieur et données inchangés ; marges excessives bornées au rendu ; sidebar sans Disposition. Données synthétiques."""
import json
import os
from pathlib import Path

from playwright.sync_api import expect

from test_p5_batch3_clipboard import app, trame, save  # noqa: F401
from test_p10_01_composants_graphiques import creer, graphe, element, cliquer, noeud
from test_p10_01_correctifs_d1_d10 import modifier_el
from test_p6_batch02_textes import capture
from test_p10_06_workspace import onglet, bouton, RUBAN
from test_p10_06_d7_zone_de_trace import GEO, exploitable

MENU = ".dm-workspace-menu:not(.dm-anim-sortie) .dm-workspace-margins"
PLOT = '.dm-workspace-slide [data-dm-element-id="ga"] [data-chart-part="plotArea"]'


def journal(nom, data):
    d = os.environ.get("TRAME_P6_AUDIT_DIR")
    if d:
        Path(d, nom + ".json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def ouvrir(page, eid="ga"):
    cliquer(page, eid, .5, .5)
    onglet(page, "Format")
    bouton(page, "Marges").click()
    expect(page.locator(MENU)).to_be_visible()
    return page.locator(MENU)


def zone(page, eid="ga"):
    """Zone de tracé (fractions du cadre, data-chart-parts) et cadre extérieur du graphique."""
    return page.evaluate("""eid => { const s = document.querySelector('.dm-workspace-slide [data-dm-element-id="' + eid + '"] svg.dm-workspace-chart');
      return (JSON.parse(s.getAttribute('data-chart-parts')) || {}).plot || null; }""", eid)


def serveur(page, pid, eid):
    """État enregistré lu SANS enregistrer (Ctrl+S / clic fermeraient le menu ouvert)."""
    p = page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)
    return next(e for s in p["slides"] for e in s["elements"] if e["elementId"] == eid)


def cadre(e):
    return e["layout"]


def test_menu_poc_ouverture_ne_modifie_rien_et_clair_sombre(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe("ga", w=.6, h=.6)])
    avant = element(page, pid, "ga")
    m = ouvrir(page)
    assert m.get_by_text("Marges intérieures", exact=True).count() == 1 and m.get_by_text("Réglage rapide").count() == 1
    assert [b.inner_text() for b in m.locator(".dm-workspace-margins__preset").all()] == ["Auto", "Compactes", "Larges", "Perso."]
    assert [m.get_by_label(c, exact=True).count() for c in ("Haut", "Gauche", "Droite", "Bas")] == [1, 1, 1, 1]
    assert m.get_by_role("button", name="Réinitialiser").count() == 1 and m.get_by_role("button", name="Appliquer").count() == 1
    assert m.locator("[data-mode=auto]").get_attribute("aria-pressed") == "true"
    capture(page, "P10-10-menu-clair")
    page.evaluate("document.documentElement.setAttribute('data-theme', 'dark')")
    capture(page, "P10-10-menu-sombre")
    fond = page.evaluate("getComputedStyle(document.querySelector('.dm-workspace-menu--margins')).backgroundColor")
    page.evaluate("document.documentElement.removeAttribute('data-theme')")
    assert fond != "rgb(255, 255, 255)"
    b = m.bounding_box()
    vp = page.viewport_size
    assert b["x"] >= 0 and b["y"] >= 0 and b["x"] + b["width"] <= vp["width"] and b["y"] + b["height"] <= vp["height"]
    page.keyboard.press("Escape")
    assert element(page, pid, "ga") == avant and "chartMargins" not in avant["style"]          # simple ouverture : modèle intact


def test_presets_apercu_annulation_application_une_entree(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe("ga", w=.6, h=.6)])
    avant = element(page, pid, "ga")
    p0 = zone(page)
    m = ouvrir(page)
    m.locator("[data-mode=large]").click()                                                      # aperçu : zone de tracé réduite, modèle intact
    p_large = zone(page)
    assert p_large[2] < p0[2] and p_large[3] < p0[3], (p0, p_large)
    assert serveur(page, pid, "ga") == avant
    m.locator("[data-mode=compact]").click()
    p_compact = zone(page)
    assert p_compact[2] > p_large[2]                                                           # compactes : plus d'espace que larges
    assert [m.get_by_label(c, exact=True).input_value() for c in ("Haut", "Droite", "Bas", "Gauche")] == ["6", "6", "6", "6"]
    page.keyboard.press("Escape")                                                              # annulation : rendu et modèle initiaux
    assert zone(page) == p0 and element(page, pid, "ga") == avant
    m = ouvrir(page)
    m.locator("[data-mode=large]").click()
    cliquer(page, "ga", .5, .02)                                                               # clic extérieur : annule aussi
    assert zone(page) == p0 and "chartMargins" not in element(page, pid, "ga")["style"]
    m = ouvrir(page)
    m.locator("[data-mode=large]").click()
    m.get_by_role("button", name="Appliquer").click()
    e = element(page, pid, "ga")
    assert e["style"]["chartMargins"] == {"mode": "large", "top": 28, "right": 28, "bottom": 28, "left": 28} and zone(page) == p_large
    assert cadre(e) == cadre(avant) and e["content"] == avant["content"] and e["bindings"] == avant["bindings"]   # cadre et données intacts
    page.keyboard.press("Control+z")                                                           # UNE seule entrée d'historique
    assert "chartMargins" not in element(page, pid, "ga")["style"] and zone(page) == p0
    page.keyboard.press("Control+y")
    assert element(page, pid, "ga")["style"]["chartMargins"]["mode"] == "large"
    page.reload()
    page.wait_for_selector('.dm-workspace-slide [data-dm-element-id="ga"] svg')
    assert zone(page) == p_large                                                               # F5
    m = ouvrir(page)                                                                           # Réinitialiser = Auto
    assert m.locator("[data-mode=large]").get_attribute("aria-pressed") == "true"
    m.get_by_role("button", name="Réinitialiser").click()
    m.get_by_role("button", name="Appliquer").click()
    assert "chartMargins" not in element(page, pid, "ga")["style"] and zone(page) == p0       # automatique = comportement historique
    journal("p10_10_zones", {"auto": p0, "larges": p_large, "compactes": p_compact})


def test_personnalise_quatre_marges_asymetriques_et_validation(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe("ga", w=.6, h=.6)])
    avant = element(page, pid, "ga")
    m = ouvrir(page)
    for nom, v in (("Haut", "40"), ("Bas", "3"), ("Gauche", "55"), ("Droite", "0")):
        m.get_by_label(nom, exact=True).fill(v)
    m.get_by_label("Haut", exact=True).fill("999")                                              # borné à 60
    assert m.get_by_label("Haut", exact=True).input_value() in ("60", "999")
    m.get_by_label("Haut", exact=True).press("Tab")
    assert m.get_by_label("Haut", exact=True).input_value() == "60"
    m.get_by_label("Bas", exact=True).fill("")                                                  # saisie vide ignorée
    assert m.locator("[data-mode=custom]").get_attribute("aria-pressed") == "true"
    m.get_by_label("Bas", exact=True).fill("3")
    capture(page, "P10-10-personnalise-asymetrique")
    m.get_by_role("button", name="Appliquer").click()
    e = element(page, pid, "ga")
    assert e["style"]["chartMargins"] == {"mode": "custom", "top": 60, "right": 0, "bottom": 3, "left": 55}
    assert cadre(e) == cadre(avant) and e["content"] == avant["content"] and e["style"]["axisY"] == avant["style"]["axisY"]
    pl = zone(page)
    assert pl[2] > 0 and pl[3] > 0 and all(isinstance(v, (int, float)) and v == v for v in pl)
    journal("p10_10_personnalise", {"chartMargins": e["style"]["chartMargins"], "zone": pl, "cadre": cadre(e)})


def test_marges_excessives_petit_graphique_aucun_rendu_invalide(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe("ga", w=120 / 960, h=100 / 540)])
    modifier_el(page, pid, "ga", "e.style.chartMargins = { mode: 'custom', top: 60, right: 60, bottom: 60, left: 60 };")
    svg = noeud(page, "ga").locator("svg.dm-workspace-chart")
    assert svg.get_attribute("data-margins-clamped") in ("1", None) and (svg.get_attribute("data-margins-ignored") == "1" or svg.get_attribute("data-margins-clamped") == "1")   # repli au rendu seulement
    pl = zone(page)
    assert pl[2] > 0.05 and pl[3] > 0.05, pl
    assert not [x for x in page.evaluate("() => [...document.querySelectorAll('.dm-workspace-slide svg *')].flatMap(n => ['x','y','width','height','cx','cy','d'].map(a => n.getAttribute(a)))")
                if x and ("NaN" in x or "Infinity" in x)]
    assert element(page, pid, "ga")["style"]["chartMargins"]["top"] == 60                       # valeurs enregistrées intactes
    g = page.evaluate(GEO, "ga")
    assert not exploitable(g, "column"), exploitable(g, "column")
    capture(page, "P10-10-marges-excessives")


def test_types_de_graphiques_et_ancien_graphique(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe("ga", w=.3, h=.35, x=.02), graphe("gl", kind="line", w=.3, h=.35, x=.35), graphe("gb", kind="bar", w=.3, h=.35, x=.68),
                      graphe("gd", kind="doughnut", w=.3, h=.3, x=.02, y=.55), graphe("gn", kind="scatter", w=.3, h=.3, x=.35, y=.55)])
    ancien = {k: element(page, pid, k) for k in ("ga", "gl", "gb", "gd", "gn")}
    for eid in ancien:
        modifier_el(page, pid, eid, "e.style.chartMargins = { mode: 'custom', top: 20, right: 5, bottom: 30, left: 10 };")
        assert noeud(page, eid).locator("svg.dm-workspace-chart").count() == 1
        pl = zone(page, eid)
        assert pl is None or (pl[2] > 0.1 and pl[3] > 0.1), (eid, pl)
        e = element(page, pid, eid)
        assert e["content"] == ancien[eid]["content"] and e["layout"] == ancien[eid]["layout"]
    capture(page, "P10-10-types")


def test_sidebar_sans_disposition_et_groupe(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe("ga", w=.4, h=.5, group="grp-1")])
    cliquer(page, "ga", .5, .5)
    page.mouse.dblclick(*__import__("test_p10_01_composants_graphiques").point(page, "ga", .5, .5))   # membre seul
    onglet(page, "Format")
    bouton(page, "Marges").click()
    m = page.locator(MENU)
    m.locator("[data-mode=compact]").click()
    m.get_by_role("button", name="Appliquer").click()
    e = element(page, pid, "ga")
    assert e["groupId"] == "grp-1" and e["style"]["chartMargins"]["mode"] == "compact"
    cliquer(page, "ga", .5, .5)
    onglet(page, "Accueil")
    bouton(page, "Personnaliser").click()
    page.wait_for_selector(".dm-panel-customize")
    assert [t.inner_text() for t in page.locator(".dm-panel-customize [role=tab]").all()] == ["Couleurs", "Textes", "Axes"]
    assert page.locator(".dm-panel-customize [data-dm-section=layout]").count() == 0
    capture(page, "P10-10-sidebar-sans-disposition")
