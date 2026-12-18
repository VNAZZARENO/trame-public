"""Phase 10 batch 2 — recette du menu contextuel (P10-20), du tri (P10-18) et du Repérage (P10-19) dans le VRAI Workspace,
avec assertions AVANT chaque capture (correctif D6 : une capture n'est jamais une preuve sans assertion sur son contenu).

Objets ciblés par leur identifiant réel du modèle (data-dm-element-id), jamais « le premier objet contenant un SVG ».
Banc synthétique (ancien format : tableau relié avec en-tête historique, migré en 1re ligne ; graphiques) + zone de texte,
formes (dont une verrouillée), groupe, tableau à en-tête masqué. Captures écrites seulement si TRAME_P10_PREUVES est défini.
"""
import os
import re
from pathlib import Path

from playwright.sync_api import expect

from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import _el, elements_de_test

DOSSIER = os.environ.get("TRAME_P10_PREUVES")
MENU = ".dm-workspace-menu:not(.dm-anim-sortie):not(.dm-workspace-menu--sub)"
SOUS = ".dm-workspace-menu--sub"
AJOUTS = """[['tx-1', 'text', .32, .42, .2, .1, false, null], ['sh-a', 'shape', .58, .45, .1, .1, false, null],
  ['sh-l', 'shape', .74, .45, .1, .1, true, null], ['sh-g1', 'shape', .58, .72, .08, .08, false, 'grp-1'], ['sh-g2', 'shape', .70, .72, .08, .08, false, 'grp-1']]
  .map(([id, kind, x, y, width, height, locked, g]) => { const e = U.createElement(kind); Object.assign(e, {elementId: id, name: id, locked, layout: {x, y, width, height, rotation: 0}});
    if (kind === 'shape') e.content.shapeType = 'rect'; if (g) Object.assign(e, {groupId: g, groupName: 'Groupe test'}); return e; })"""


def cap(page, nom):
    if DOSSIER:
        d = Path(DOSSIER) / "captures"
        d.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(d / f"{nom}.png"), animations="disabled")


def objet(page, eid):
    return page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}']")


def cellule(page, eid, rk, ck):
    return page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}'] td[data-dm-row='{rk}'][data-dm-col='{ck}']")


def structure(page):
    """{'rapides': [...], 'lignes': [...], 'sous': {catégorie: [intitulés]}} du menu ouvert (sous-menus survolés)."""
    menu = page.locator(MENU)
    expect(menu).to_be_visible()
    out = {"rapides": menu.locator(".dm-workspace-menu__quickbtn").evaluate_all("ns => ns.map(n => n.getAttribute('aria-label'))"),
           "lignes": [t.split("\n")[0].strip() for t in menu.locator(":scope > .dm-workspace-menu__item").all_inner_texts()], "sous": {}}
    for cat in [x for x in out["lignes"] if x in ("Trier", "Lignes et colonnes", "Organiser", "Sélection et outils")]:
        menu.get_by_role("menuitem", name=cat, exact=True).hover()
        expect(page.locator(SOUS)).to_have_count(1)
        out["sous"][cat] = [t.split("\n")[0].strip() for t in page.locator(SOUS).locator(".dm-workspace-menu__item").all_inner_texts()]
    return out


def fermer(page):
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
    expect(page.locator(MENU)).to_have_count(0)


def dans_la_fenetre(page, sel):
    b, v = page.locator(sel).bounding_box(), page.viewport_size
    assert b["x"] >= 0 and b["y"] >= 0 and b["x"] + b["width"] <= v["width"] and b["y"] + b["height"] <= v["height"], (sel, b, v)


def test_recette_menu_tri_reperage_captures(ws):  # noqa: F811
    masque = _el("el-masque", "table", (0.02, 0.42, 0.25, 0.2), {
        "columns": [{"columnKey": "c1", "header": "Fonds"}, {"columnKey": "c2", "header": "Perf."}],
        "rows": [{"rowKey": f"m{i}", "cells": {"c1": {"value": n, "bindingId": None}, "c2": {"value": v, "bindingId": None}}}
                 for i, (n, v) in enumerate((("ZZ A", 3.0), ("ZZ B", 1.0), ("ZZ C", 2.0)), start=1)]},
        {"fontFamily": "Calibri", "fontSizePt": 11, "headerBackground": "#1D4274", "headerColor": "#FFFFFF", "bodyColor": "#101828",
         "borderColor": "#DFE4EA", "zebra": False, "showHeader": False,
         "columnStyles": {c: {"align": "left", "widthRatio": None, "format": {"kind": "number" if c == "c2" else "text", "decimals": 1, "currency": None}} for c in ("c1", "c2")}}, [])
    courbe = elements_de_test()[4]
    courbe["layout"] = {"x": 0.45, "y": 0.03, "width": 0.3, "height": 0.3, "rotation": 0}   # aucun chevauchement
    page, pid = ws(elements_de_test()[:1] + [courbe, masque], ajouts=AJOUTS)
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-tab'] td[data-dm-row='r0']")
    # --- P10-19 : Repérage classique sans bandes, détaillé avec bandes, OFF ---
    page.get_by_role("tab", name="Affichage", exact=True).click()
    detect = page.locator(".dm-workspace-ribbon [aria-label='Repérage'][aria-pressed]").first
    if detect.get_attribute("aria-pressed") != "true":
        detect.click()
    page.mouse.move(5, 5)
    bande = "() => getComputedStyle(document.querySelector(\".dm-workspace-slide [data-dm-element-id='el-tab'] td[data-dm-binding-id]\")).boxShadow"
    assert page.evaluate(bande) == "none"
    cap(page, "P10-19_1_reperage_classique_sans_bandes")
    page.locator(".dm-workspace-ribbon [aria-label='Repérage détaillé'][aria-pressed]").click()
    page.mouse.move(5, 5)
    assert page.evaluate(bande) != "none"
    cap(page, "P10-19_2_reperage_detaille_bandes")
    page.locator("[data-ref=btnDetect]").click()
    expect(page.locator(".dm-workspace-root--detection-detail")).to_have_count(0)
    cap(page, "P10-19_3_reperage_off")
    # --- D1 : capture P10-18 initialement en échec (ancien en-tête « Perf. » migré en 1re ligne) ---
    c = cellule(page, "el-tab", "r1", "c2")
    c.click(); c.click(button="right")
    page.locator(MENU).get_by_role("menuitem", name="Trier", exact=True).hover()
    page.locator(SOUS).get_by_role("menuitemradio", name="Tri croissant", exact=True).click()
    expect(page.locator(".dm-workspace-toast").last).to_contain_text("1re ligne = en-tête (fixe)")   # refus explicite, jamais de déduction
    c.click(); c.click(button="right")
    page.locator(MENU).get_by_role("menuitem", name="Trier", exact=True).hover()
    page.locator(SOUS).get_by_role("menuitemcheckbox", name="1re ligne = en-tête (fixe)").click()
    expect(page.locator(".dm-workspace-toast", has_text="Tri refusé")).to_have_count(0, timeout=12000)   # refus volontaire expiré
    cap(page, "P10-18_1_avant_tri")
    for sens, ordre in (("Tri croissant", ["r0", "r2", "r1", "r3"]), ("Tri décroissant", ["r0", "r1", "r2", "r3"])):
        c = cellule(page, "el-tab", "r2" if sens == "Tri croissant" else "r1", "c2")
        c.click(); c.click(button="right")
        page.locator(MENU).get_by_role("menuitem", name="Trier", exact=True).hover()
        page.locator(SOUS).get_by_role("menuitemradio", name=sens, exact=True).click()   # P12-02 : sens = choix exclusifs, tri actif
        expect(page.locator(".dm-workspace-toast").last).to_contain_text("actif sur la colonne")
        rangs = objet(page, "el-tab").locator("tbody tr").evaluate_all("trs => trs.map(t => t.querySelector('td').dataset.dmRow)")
        assert rangs == ordre, (sens, rangs)
        assert objet(page, "el-tab").locator("tbody tr").first.inner_text().startswith("Fonds")   # en-tête en place
    page.mouse.move(5, 5)
    expect(page.locator(".dm-workspace-toast", has_text="Tri refusé")).to_have_count(0)
    expect(page.locator(".dm-workspace-toast").last).to_contain_text("Tri décroissant actif")
    cap(page, "P10-18_2_apres_tri_decroissant")
    # en-tête masqué (ancien format, showHeader false) : aucune ligne d'en-tête créée, toutes les lignes triées
    c = cellule(page, "el-masque", "m2", "c2")
    c.click(); c.click(button="right")
    page.locator(MENU).get_by_role("menuitem", name="Trier", exact=True).hover()
    page.locator(SOUS).get_by_role("menuitemradio", name="Tri croissant", exact=True).click()
    assert objet(page, "el-masque").locator("tbody tr").evaluate_all("trs => trs.map(t => t.querySelector('td').dataset.dmRow)") == ["m2", "m3", "m1"]
    # --- P10-20 : 13 contextes ---
    # 1. tableau entier (objet sélectionné, sans cellule) : Trier présent mais tri désactivé avec raison
    objet(page, "el-tab").click(position={"x": 3, "y": 3}); page.keyboard.press("Escape")
    objet(page, "el-tab").click(button="right", position={"x": 3, "y": 3})
    s = structure(page)
    assert s["rapides"] == ["Couper", "Copier", "Coller", "Dupliquer", "Supprimer"] and "Trier" in s["lignes"] and "Lignes et colonnes" in s["sous"]
    cap(page, "P10-20_1_menu_tableau"); fermer(page)
    # 2. cellule : Trier avec section Tri automatique et en-tête ; menu < 330 px
    c = cellule(page, "el-tab", "r2", "c2"); c.click(); c.click(button="right")
    s = structure(page)
    assert s["sous"]["Trier"] == ["Tri croissant", "Tri décroissant", "Désactiver le tri", "1re ligne = en-tête (fixe)"], s   # P12-02 : menu unique
    assert s["sous"]["Lignes et colonnes"][0] == "Supprimer les cellules sélectionnées" and page.locator(MENU).bounding_box()["height"] < 330
    cap(page, "P10-20_2_menu_cellule"); fermer(page)
    # 13. sous-menu Trier : section « Tri automatique », mode actif identifiable (radio coché), en-tête coché
    c.click(); c.click(button="right")
    page.locator(MENU).get_by_role("menuitem", name="Trier", exact=True).hover()
    sous = page.locator(SOUS)
    expect(sous.locator(".dm-workspace-menu__head")).to_have_text(re.compile("^Colonne B"))
    expect(sous.locator(".dm-workspace-menu__note")).to_have_text(re.compile("^Tri actif : B · .* · décroissant$"))   # P12-02 : le dernier tri choisi reste actif
    expect(sous.get_by_role("menuitemradio", name="Tri décroissant")).to_have_attribute("aria-checked", "true")
    expect(sous.get_by_role("menuitemradio", name="Tri croissant")).to_have_attribute("aria-checked", "false")
    expect(sous.get_by_role("menuitemcheckbox", name="1re ligne = en-tête (fixe)")).to_have_attribute("aria-checked", "true")
    cap(page, "P10-20_13_sous_menu_trier_tri_automatique"); fermer(page)
    # 3. plusieurs cellules (deux colonnes) : tri désactivé, raison explicite ; sélection conservée
    cellule(page, "el-tab", "r1", "c1").click(); cellule(page, "el-tab", "r2", "c2").click(modifiers=["Shift"])
    cellule(page, "el-tab", "r2", "c2").click(button="right")
    expect(page.locator(".dm-workspace-slide .dm-workspace-cell--selected")).to_have_count(4)
    page.locator(MENU).get_by_role("menuitem", name="Trier", exact=True).hover()
    for nom, role in (("Tri croissant", "menuitemradio"), ("Tri décroissant", "menuitemradio")):
        b = page.locator(SOUS).get_by_role(role, name=re.compile("^" + nom)).first
        expect(b).to_be_disabled()
        assert "une seule colonne" in b.get_attribute("title")
    cap(page, "P10-20_3_menu_plusieurs_cellules"); fermer(page)
    # 4. graphique (objet chart du modèle) : pas de tri ni de lignes et colonnes ; Modifier les données, Personnaliser
    objet(page, "el-courbe").click(); objet(page, "el-courbe").click(button="right")
    s = structure(page)
    assert "Modifier les données" in s["lignes"] and "Ouvrir Personnaliser" in s["lignes"] and "Trier" not in s["lignes"] and "Lignes et colonnes" not in s["lignes"], s
    cap(page, "P10-20_4_menu_graphique"); fermer(page)
    # 5. zone de texte
    objet(page, "tx-1").click(); objet(page, "tx-1").click(button="right")
    s = structure(page)
    assert "Modifier le texte" in s["lignes"] and "Trier" not in s["lignes"] and "Ouvrir Personnaliser" not in s["lignes"], s
    cap(page, "P10-20_5_menu_texte"); fermer(page)
    # 6. forme
    objet(page, "sh-a").click(); objet(page, "sh-a").click(button="right")
    s = structure(page)
    assert "Trier" not in s["lignes"] and "Organiser" in s["lignes"] and "Verrouiller la position et la taille" in s["sous"]["Organiser"], s
    cap(page, "P10-20_6_menu_forme"); fermer(page)
    # 7. groupe : Dissocier disponible
    objet(page, "sh-g1").click(); objet(page, "sh-g1").click(button="right")
    expect(page.locator(MENU).get_by_role("menuitem", name="Organiser", exact=True)).to_be_visible()
    page.locator(MENU).get_by_role("menuitem", name="Organiser", exact=True).hover()
    expect(page.locator(SOUS).get_by_role("menuitem", name="Dissocier", exact=True)).to_be_enabled()
    expect(page.locator(SOUS).get_by_role("menuitem", name="Grouper", exact=True)).to_be_disabled()
    cap(page, "P10-20_7_menu_groupe"); fermer(page)
    # 8. sélection multiple : Grouper disponible, pas de tri
    objet(page, "sh-a").click(); objet(page, "tx-1").click(modifiers=["Control"]); objet(page, "tx-1").click(button="right")
    s = structure(page)
    assert "Trier" not in s["lignes"], s
    page.locator(MENU).get_by_role("menuitem", name="Organiser", exact=True).hover()
    expect(page.locator(SOUS).get_by_role("menuitem", name="Grouper", exact=True)).to_be_enabled()
    cap(page, "P10-20_8_menu_selection_multiple"); fermer(page)
    # 9. objet verrouillé : Déverrouiller proposé, ordre de plan désactivé
    objet(page, "sh-l").click(); objet(page, "sh-l").click(button="right")
    page.locator(MENU).get_by_role("menuitem", name="Organiser", exact=True).hover()
    expect(page.locator(SOUS).get_by_role("menuitem", name="Déverrouiller", exact=True)).to_be_enabled()
    expect(page.locator(SOUS).get_by_role("menuitem", name="Premier plan", exact=True)).to_be_disabled()
    cap(page, "P10-20_9_menu_objet_verrouille"); fermer(page)
    # 10. collage spécial : la flèche de Coller ouvre le menu Coller P9-10 (aucun doublon dans le menu principal)
    objet(page, "sh-a").click(); page.keyboard.press("Control+c")
    objet(page, "sh-a").click(button="right")
    assert page.locator(MENU).get_by_role("menuitem", name=re.compile("^Collage spécial")).count() == 0
    page.locator(MENU).locator(".dm-workspace-menu__quickmore").click()
    expect(page.locator(".dm-workspace-menu").get_by_role("menuitem", name=re.compile("^Collage spécial"))).to_be_visible()
    cap(page, "P10-20_10_menu_coller_options"); fermer(page)
    # 12. navigation clavier : ↓ jusqu'à Trier, → ouvre, ← revient, Échap ferme ; aucune mutation à l'ouverture
    c = cellule(page, "el-tab", "r2", "c2"); c.click(); c.click(button="right")
    page.locator(MENU).get_by_role("menuitem", name="Trier", exact=True).focus()
    page.keyboard.press("ArrowRight")
    expect(page.locator(SOUS).get_by_role("menuitemradio", name="Tri croissant", exact=True)).to_be_focused()
    page.keyboard.press("ArrowDown")
    expect(page.locator(SOUS).get_by_role("menuitemradio", name="Tri décroissant", exact=True)).to_be_focused()
    cap(page, "P10-20_12_navigation_clavier")
    page.keyboard.press("ArrowLeft")
    expect(page.locator(MENU).get_by_role("menuitem", name="Trier", exact=True)).to_be_focused()
    page.keyboard.press("Escape")
    expect(page.locator(MENU)).to_have_count(0)
    # 11. petit écran : menu et sous-menu entièrement visibles
    page.set_viewport_size({"width": 800, "height": 560})
    c = cellule(page, "el-tab", "r2", "c2"); c.click(); c.click(button="right")
    dans_la_fenetre(page, MENU)
    page.locator(MENU).get_by_role("menuitem", name="Organiser", exact=True).hover()
    dans_la_fenetre(page, SOUS)
    cap(page, "P10-20_11_petit_ecran_sous_menu")
    page.locator(MENU).get_by_role("menuitem", name="Trier", exact=True).hover()
    dans_la_fenetre(page, SOUS)
    fermer(page)
