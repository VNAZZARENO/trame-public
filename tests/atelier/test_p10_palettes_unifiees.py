"""P10 — palettes de couleurs unifiées (vrai Workspace TRAME, serveur isolé, données synthétiques) : la palette du ruban Accueil
(couleurs du thème, nuances, standard, récentes, Autres couleurs… = code HEX validé + Appliquer) est la SEULE expérience de choix
de couleur ; plus aucun sélecteur système (input[type=color], dialogue Windows « Couleurs »).
Menus convertis : Quadrillage (P10-13), Étiquettes : options (P10-08), éditeur de thèmes de tableaux (P10-14/P10-16) ; référence : ruban
(surlignage P10-17). Pour chacun : bonne propriété du bon objet, valeur stockée exacte (comparée dans le modèle, pas seulement à
l'écran), autres styles et données intacts, ouverture / fermeture sans modification, HEX invalide refusé, Auto / Aucune, Undo / Redo,
sauvegarde, F5, résolutions 1920×1080, 1280×720, 1024×768, aucune erreur JavaScript."""
import json
import os
from pathlib import Path

import pytest
from playwright.sync_api import expect

from banc_phase4 import ws  # noqa: F401
from banc_final_phase4 import final_scene  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import elements_de_test, td, serveur
from test_tableaux_excel import onglet
from test_p10_11_menu_axes import element, enregistrer
from test_p10_13_quadrillage import ouvrir as ouvrir_quadrillage, ctl, fermer, lignes, de, modele, GM, EID
from test_p10_14_themes_tableaux import ouvrir as ouvrir_themes, th, cell, champ, stylec, DLG

PAL = ".dm-palette"
DOSSIER = os.environ.get("TRAME_P10_PREUVES")
RESOLUTIONS = [(1920, 1080), (1280, 720), (1024, 768)]


def cap(page, nom):
    if DOSSIER:
        d = Path(DOSSIER) / "captures"
        d.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(d / f"{nom}.png"), animations="disabled")


def palette_ouverte(page):
    pal = page.locator(PAL)
    expect(pal).to_be_visible()
    b = pal.bounding_box()
    vw, vh = page.evaluate("() => [innerWidth, innerHeight]")
    assert b["x"] >= 0 and b["y"] >= 0 and b["x"] + b["width"] <= vw + 1 and b["y"] + b["height"] <= vh + 1, (b, vw, vh)   # dans la fenêtre
    assert pal.locator("input[type=color]").count() == 0                                       # plus de sélecteur système
    titres = pal.locator(".dm-palette__title").all_inner_texts()
    assert titres[:2] == ["Couleurs du thème", "Couleurs standard"], titres
    return pal


def theme_couleur(pal, rang=6):
    return pal.locator(".dm-palette__grid").first.locator("[data-color]").nth(rang)


def nuance(pal, rang=6):
    g = pal.locator(".dm-palette__grid").first
    n = g.evaluate("g => getComputedStyle(g).gridTemplateColumns.split(' ').length")
    return g.locator("[data-color]").nth(n * 2 + rang)                                          # 2e ligne de nuances


def standard(pal, hexa):
    return pal.locator(".dm-palette__grid").nth(1).locator(f"[data-color='{hexa}']")


def hex_dans_palette(page, pal, valeur):
    if pal.locator(".dm-palette__custom").is_hidden():                                          # « Autres couleurs… » bascule l'affichage
        pal.locator(".dm-palette__more").click()
    pal.locator(".dm-palette__hex").fill(valeur)
    pal.get_by_role("button", name="Appliquer", exact=True).click()


def sans_systeme(page):
    assert page.locator(".dm-workspace-root input[type=color], .dm-workspace-overlay input[type=color]").count() == 0


# ---------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("w,h", RESOLUTIONS)
def test_quadrillage_palette_commune(ws, w, h):  # noqa: F811
    page, pid = ws()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.set_viewport_size({"width": w, "height": h})
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{EID}'] svg")
    st0, autres0 = modele(page, pid)
    ouvrir_quadrillage(page)
    sans_systeme(page)
    assert ctl(page, "color-palette").count() == 1 and page.locator(f"{GM} .dm-gridmenu__sw").count() == 0   # plus de pastilles propres au menu
    # ouvrir puis fermer la palette sans choisir : rien ne change, le menu reste ouvert
    ctl(page, "color-palette").click()
    palette_ouverte(page)
    cap(page, f"palettes_quadrillage_{w}x{h}")
    page.keyboard.press("Escape")
    expect(page.locator(PAL)).to_have_count(0)
    expect(page.locator(GM)).to_be_visible()
    # couleur du thème (horizontal seulement) : stockée telle quelle dans gridlines.value
    ctl(page, "target").select_option("horizontal")
    ctl(page, "color-palette").click()
    pal = palette_ouverte(page)
    tc = theme_couleur(pal).get_attribute("data-color")
    theme_couleur(pal).click()
    expect(page.locator(PAL)).to_have_count(0)
    expect(page.locator(GM)).to_be_visible()                                                    # le menu Quadrillage reste ouvert
    assert ctl(page, "color-palette").evaluate("n => n === document.activeElement")               # focus rendu à la pastille
    if (w, h) != (1280, 720):
        fermer(page)
        s, autres = modele(page, pid)
        assert s["gridlines"]["value"] == {"color": tc} and autres == autres0
        assert not erreurs, erreurs
        return
    # parcours complet à 1280×720 : nuance, standard, HEX invalide puis valide, Auto, Undo / Redo, F5
    ctl(page, "color-palette").click(); pal = palette_ouverte(page)
    nc = nuance(pal).get_attribute("data-color"); nuance(pal).click()
    assert {l["stroke"] for l in de(lignes(page), "value")} == {page.evaluate("h => { const d = document.createElement('i'); d.style.color = h; document.body.appendChild(d); const c = getComputedStyle(d).color; d.remove(); return c; }", nc)}
    ctl(page, "color-palette").click(); pal = palette_ouverte(page)
    standard(pal, "#0070C0").click()
    ctl(page, "color-palette").click(); pal = palette_ouverte(page)
    hex_dans_palette(page, pal, "#12G45Z")
    expect(pal.locator(".dm-palette__err")).to_contain_text("6 chiffres hexadécimaux")       # HEX invalide : refusé, rien d'appliqué
    hex_dans_palette(page, pal, "#1f9a87")
    expect(page.locator(PAL)).to_have_count(0)
    assert ctl(page, "color-hex").input_value() == "#1F9A87"
    g = lignes(page)
    assert {l["stroke"] for l in de(g, "value")} == {"rgb(31, 154, 135)"} and {l["stroke"] for l in de(g, "category")} != {"rgb(31, 154, 135)"}
    fermer(page)
    s, autres = modele(page, pid)
    assert s["gridlines"]["value"] == {"color": "#1F9A87"} and autres == autres0                # bonne propriété, données / axes / séries intacts
    page.keyboard.press("Control+z")
    assert modele(page, pid)[0]["gridlines"]["value"]["color"] == "#0070C0"
    page.keyboard.press("Control+y")
    assert modele(page, pid)[0]["gridlines"]["value"]["color"] == "#1F9A87"
    ouvrir_quadrillage(page)
    ctl(page, "target").select_option("horizontal")
    ctl(page, "color-auto").click()                                                             # Auto : couleur retirée (jeton du thème)
    fermer(page)
    assert "color" not in (modele(page, pid)[0].get("gridlines") or {}).get("value", {})
    page.keyboard.press("Control+z")
    s, _ = modele(page, pid)
    assert s["gridlines"]["value"]["color"] == "#1F9A87"
    page.reload(); page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{EID}'] svg")      # F5
    s5, autres5 = modele(page, pid)
    assert s5["gridlines"] == s["gridlines"] and autres5 == autres0
    ouvrir_quadrillage(page); ctl(page, "target").select_option("horizontal")
    ctl(page, "color-palette").click(); palette_ouverte(page); page.keyboard.press("Escape")       # ouvrir / fermer après F5 : inchangé
    fermer(page)
    assert modele(page, pid)[0]["gridlines"] == s["gridlines"]
    assert not erreurs, erreurs


# ---------------------------------------------------------------------------------------------------------------------------------
def etiquettes(page):
    r = page.locator(".dm-workspace-ribbon")
    page.locator(f".dm-workspace-slide [data-dm-element-id='{EID}']").click()
    r.get_by_role("tab", name="Format", exact=True).click()
    r.get_by_role("button", name="Étiquettes : options", exact=True).click()
    m = page.locator(".dm-workspace-menu:not(.dm-anim-sortie) .dm-workspace-labels-menu")
    expect(m).to_be_visible()
    return m


@pytest.mark.parametrize("w,h", RESOLUTIONS)
def test_etiquettes_palette_commune(ws, w, h):  # noqa: F811
    page, pid = ws()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.set_viewport_size({"width": w, "height": h})
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{EID}'] svg")
    page.locator(f".dm-workspace-slide [data-dm-element-id='{EID}']").click()
    r = page.locator(".dm-workspace-ribbon")
    r.get_by_role("tab", name="Format", exact=True).click()
    r.get_by_role("button", name="Étiquettes", exact=True).click()                             # étiquettes ON (commande existante)
    e0 = element(enregistrer(page, pid), EID)
    dl0 = e0["style"]["dataLabels"]
    m = etiquettes(page)
    sans_systeme(page)
    picker = m.locator(".dm-workspace-labels-menu__picker")
    assert picker.evaluate("n => n.tagName") == "BUTTON"
    picker.click(); palette_ouverte(page)
    cap(page, f"palettes_etiquettes_{w}x{h}")
    page.keyboard.press("Escape")
    expect(page.locator(PAL)).to_have_count(0)
    assert element(enregistrer(page, pid), EID)["style"]["dataLabels"] == dl0                   # ouvrir / fermer : inchangé
    m = etiquettes(page)
    m.locator(".dm-workspace-labels-menu__picker").click()
    standard(palette_ouverte(page), "#C00000").click()
    expect(page.locator(PAL)).to_have_count(0)
    e1 = element(enregistrer(page, pid), EID)
    assert e1["style"]["dataLabels"] == {**dl0, "color": "#C00000"}                             # seule la couleur des étiquettes change
    assert {k: v for k, v in e1["style"].items() if k != "dataLabels"} == {k: v for k, v in e0["style"].items() if k != "dataLabels"}
    assert e1["content"] == e0["content"] and e1.get("bindings") == e0.get("bindings")
    if (w, h) != (1280, 720):
        assert not erreurs, erreurs
        return
    # Auto (couleur de la série) puis retour à la dernière couleur ; HEX du menu ; Undo / Redo ; F5
    m = etiquettes(page)
    m.locator(".dm-workspace-labels-menu__check input").check()                                # Auto : couleur de la série
    expect(m.locator(".dm-workspace-labels-menu__hex")).to_have_value("")
    m.locator(".dm-workspace-labels-menu__check input").uncheck()                              # même menu : dernière couleur reprise, sans conversion
    assert element(enregistrer(page, pid), EID)["style"]["dataLabels"]["color"] == "#C00000"
    m = etiquettes(page)
    m.locator(".dm-workspace-labels-menu__picker").click()
    hex_dans_palette(page, palette_ouverte(page), "#0070c0")
    assert element(enregistrer(page, pid), EID)["style"]["dataLabels"]["color"] == "#0070C0"
    page.keyboard.press("Escape")
    page.keyboard.press("Control+z")
    assert element(enregistrer(page, pid), EID)["style"]["dataLabels"]["color"] == "#C00000"
    page.keyboard.press("Control+y")
    e2 = element(enregistrer(page, pid), EID)
    assert e2["style"]["dataLabels"]["color"] == "#0070C0"
    page.reload(); page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{EID}'] svg")
    assert element(serveur(page, pid), EID) == e2                                               # F5 : élément identique
    assert not erreurs, erreurs


# ---------------------------------------------------------------------------------------------------------------------------------
def test_editeur_themes_tableaux_palette_commune(final_scene):  # noqa: F811
    s = final_scene
    pid = s.create(elements_de_test())
    p = s.page
    t0 = s.element(pid)
    d = ouvrir_themes(s)
    assert d.locator("input[type=color]").count() == 0 and d.locator(".dm-themeedit__sw").count() == 0
    for k in ("tcolor", "bg", "bcolor"):
        assert th(d, k + "-palette").count() == 1 and th(d, k + "-hex").count() == 1, k
    th(d, "lib-new").click()
    th(d, "name").fill("Thème palettes unifiées")
    base = [stylec(d, i) for i in range(30)]
    # texte : couleur standard via la palette (au-dessus de la fenêtre des thèmes), cellule 0 seulement
    cell(d, 0).click()
    th(d, "tcolor-palette").click()
    pal = palette_ouverte(p)
    assert pal.evaluate("n => +getComputedStyle(n).zIndex") > d.evaluate("n => +getComputedStyle(n.closest('.dm-workspace-overlay') || n).zIndex || 0")
    s.capture("palettes_theme_tableau")
    if DOSSIER:
        cap(p, "palettes_theme_tableau_1440x1000")
    standard(pal, "#7030A0").click()
    expect(p.locator(PAL)).to_have_count(0)
    expect(d).to_be_visible()                                                                   # la fenêtre des thèmes reste ouverte
    assert stylec(d, 0)["color"] == "rgb(112, 48, 160)" and [stylec(d, i) for i in range(1, 30)] == base[1:]
    # fond : couleur du thème, cellule 1
    cell(d, 1).click()
    th(d, "bg-palette").click(); pal = palette_ouverte(p)
    bg = theme_couleur(pal, 4).get_attribute("data-color"); theme_couleur(pal, 4).click()
    # bordure : HEX invalide refusé dans la palette, puis valide
    cell(d, 2).click(); th(d, "side-top").click()
    th(d, "bcolor-palette").click(); pal = palette_ouverte(p)
    hex_dans_palette(p, pal, "zz")
    expect(pal.locator(".dm-palette__err")).to_be_visible()
    hex_dans_palette(p, pal, "#D05B5B")
    expect(p.locator(PAL)).to_have_count(0)
    # Échap dans la palette : la palette seule se ferme
    th(d, "tcolor-palette").click(); palette_ouverte(p); p.keyboard.press("Escape")
    expect(p.locator(PAL)).to_have_count(0); expect(d).to_be_visible()
    # code HEX direct (inchangé) toujours disponible
    cell(d, 3).click(); champ(d, "tcolor-hex", "#028282")
    th(d, "save").click()
    expect(th(d, "status")).to_contain_text("enregistré")
    cat = p.evaluate("fetch('api/themes').then(r => r.json())")
    theme = next(t for t in cat["themes"] if t["name"] == "Thème palettes unifiées")
    cells = theme["cells"]
    assert cells[0]["color"] == "#7030A0" and cells[1]["background"] == bg and cells[3]["color"] == "#028282"
    assert cells[2]["borders"]["top"]["color"] == "#D05B5B"
    assert s.element(pid) == t0                                                                 # la présentation réelle n'est pas modifiée
    th(d, "close").click()
    # F5 : thème relu à l'identique ; ouvrir / fermer la palette sans choisir ne change rien
    p.reload(); td(p, "r1", "c1").wait_for()
    d = ouvrir_themes(s)
    d.locator('[data-dm-th=lib-item][title="Thème palettes unifiées"]').click()
    assert stylec(d, 0)["color"] == "rgb(112, 48, 160)"
    cell(d, 0).click(); th(d, "tcolor-palette").click(); palette_ouverte(p); p.keyboard.press("Escape")
    th(d, "save").click()
    expect(th(d, "status")).to_contain_text("enregistré")
    apres = next(t for t in p.evaluate("fetch('api/themes').then(r => r.json())")["themes"] if t["name"] == "Thème palettes unifiées")
    assert apres == theme, (apres, theme)


# ---------------------------------------------------------------------------------------------------------------------------------
def test_reference_ruban_surlignage_cellule_sans_selecteur_systeme(final_scene):  # noqa: F811
    s = final_scene
    pid = s.create(elements_de_test())
    p = s.page
    t0 = s.element(pid)
    td(p, "r1", "c2").click()                                                                   # cellule liée (DataLoader synthétique)
    onglet(p, "Accueil")
    p.locator(".dm-workspace-ribbon [aria-label='Surlignage : choisir une couleur']").first.click()
    pal = palette_ouverte(p)
    hex_dans_palette(p, pal, "#GGGGGG")
    expect(pal.locator(".dm-palette__err")).to_be_visible()
    assert pal.locator(".dm-palette__custom input").count() == 1                               # code HEX seul (+ Appliquer)
    s.capture("palettes_reference_ruban")
    hex_dans_palette(p, pal, "#92d050")
    s.save()
    t1 = s.element(pid)
    assert t1["style"]["cellStyles"]["r1"]["c2"] == {"highlightColor": "#92D050"}
    assert t1["content"] == t0["content"] and t1["bindings"] == t0["bindings"]
    assert {k: v for k, v in t1["style"].items() if k != "cellStyles"} == {k: v for k, v in t0["style"].items() if k != "cellStyles"}
    p.reload(); td(p, "r1", "c1").wait_for()
    assert s.element(pid) == t1
