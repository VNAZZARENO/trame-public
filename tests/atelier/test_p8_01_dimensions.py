"""P8-01 — formes et zones de texte sans taille minimale artificielle (8 - PHASE 8.md, BUG FEATURES N°1).

Vrai serveur Trame (banc_phase4.ws), données synthétiques, slide 960 × 540 pt. 1 px = 0,75 pt, soit dans le modèle
une largeur de 0,0008 et une hauteur de 0,0014 (plancher d'un pixel porté au pas 1e-4 du modèle).
Ruban (cm), refus des dimensions nulles / négatives / sous 1 px, poignées à la souris, Undo/Redo, sauvegarde, F5,
sélection et poignées d'un objet de 1 px ; un graphique garde sa règle (2 % de la slide).
"""
import re

from playwright.sync_api import expect

from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import elements_de_test, serveur
from test_selection_alignement import enregistrer

W1, H1 = 0.0008, 0.0014          # 1 px dans le modèle (960 × 540 pt)
UN_PX_CM = "0,0265"              # 1 px = 2,54 / 96 cm
AJOUTS = """[['sh-1', 'shape', .05, .05], ['sh-2', 'shape', .05, .30], ['sh-3', 'shape', .05, .55], ['sh-4', 'shape', .25, .55],
  ['tx-1', 'text', .25, .25]].map(([id, kind, x, y]) => { const e = U.createElement(kind);
  Object.assign(e, {elementId: id, name: id, layout: {x, y, width: .15, height: .15, rotation: 0}});
  if (kind === 'shape') e.content.shapeType = 'rect'; return e; })"""
CONTEXTUELS = ".dm-workspace-ribbon__tabs [role=tab]:not([data-tab=home]):not([data-tab=insert]):not([data-tab=view])"


def layouts(page, pid):
    return {e["elementId"]: e["layout"] for s in serveur(page, pid)["slides"] for e in s["elements"]}


def noeud(page, eid):
    return page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}']")


def selectionner(page, eid):
    b = noeud(page, eid).bounding_box()
    page.mouse.click(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)


def ruban(page, champ, valeur):
    """Saisie dans le champ Largeur / Hauteur (cm) du groupe Taille et position de l'onglet contextuel."""
    entree = page.locator(f".dm-workspace-ribbon input[aria-label='{champ} (cm)']")
    onglets = page.locator(CONTEXTUELS)
    for i in range(onglets.count()):
        if entree.count(): break
        onglets.nth(i).click()
    entree.fill(valeur)
    entree.press("Enter")


def toast(page, texte):
    expect(page.locator(".dm-workspace-toast", has_text=texte).last).to_be_visible()


def tirer(page, eid, direction, dx, dy):
    h = noeud(page, eid).locator(f".dm-workspace-handle[data-dir='{direction}']").bounding_box()
    x, y = h["x"] + h["width"] / 2, h["y"] + h["height"] / 2
    page.mouse.move(x, y); page.mouse.down()
    page.mouse.move(x + dx / 2, y + dy / 2, steps=4); page.mouse.move(x + dx, y + dy, steps=4)
    page.mouse.up()


def vider(page):
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})


def test_un_pixel_ruban_souris_refus_historique_rechargement(ws):  # noqa: F811
    page, pid = ws([elements_de_test()[1]], ajouts=AJOUTS)          # + graphique el-pie (règle inchangée)
    enregistrer(page)
    depart = layouts(page, pid)
    # 1. Ruban : rectangle de 1 px de large, Undo / Redo
    selectionner(page, "sh-1"); ruban(page, "Largeur", UN_PX_CM)
    enregistrer(page)
    assert layouts(page, pid)["sh-1"]["width"] == W1
    vider(page); page.keyboard.press("Control+z"); enregistrer(page)
    assert layouts(page, pid)["sh-1"] == depart["sh-1"]
    page.keyboard.press("Control+y"); enregistrer(page)
    assert layouts(page, pid)["sh-1"]["width"] == W1
    # 2. Ruban : rectangle de 1 px de haut
    selectionner(page, "sh-2"); ruban(page, "Hauteur", UN_PX_CM)
    # 3. Zone de texte : refus explicites (nulle, négative, sous 1 px) puis 1 px de haut
    selectionner(page, "tx-1")
    ruban(page, "Largeur", "0"); toast(page, "strictement positive")
    ruban(page, "Largeur", "-1"); toast(page, "strictement positive")
    ruban(page, "Largeur", "0,02"); toast(page, "1 pixel au minimum")
    ruban(page, "Hauteur", UN_PX_CM)
    # 4. Souris : poignée est tirée au-delà du bord gauche, poignée sud au-delà du bord haut → 1 px, jamais 2 %
    selectionner(page, "sh-3"); tirer(page, "sh-3", "e", -400, 0)
    selectionner(page, "sh-4"); tirer(page, "sh-4", "s", 0, -400)
    selectionner(page, "el-pie"); tirer(page, "el-pie", "e", -900, 0)   # graphique : minimum de 2 % conservé
    enregistrer(page)
    fin = layouts(page, pid)
    assert fin["sh-2"]["height"] == H1 and fin["sh-2"]["width"] == .15
    assert fin["tx-1"] == dict(depart["tx-1"], height=H1)              # refus : largeur intacte
    assert fin["sh-3"]["width"] == W1 and fin["sh-3"]["x"] == depart["sh-3"]["x"]
    assert fin["sh-4"]["height"] == H1 and fin["sh-4"]["y"] == depart["sh-4"]["y"]
    assert fin["el-pie"]["width"] == 0.02
    # 5. F5 : dimensions conservées, objet de 1 px dessiné, sélectionnable avec ses poignées
    page.reload(); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='sh-3']")
    assert layouts(page, pid) == fin
    slide = page.locator(".dm-workspace-slide").bounding_box()
    b = noeud(page, "sh-3").bounding_box()
    assert 0 < b["width"] <= 3 * slide["width"] / 960 * 0.75 + 1   # ≈ 1 px à l'échelle d'affichage
    selectionner(page, "sh-3")
    expect(noeud(page, "sh-3")).to_have_class(re.compile("dm-workspace-el--selected"))
    assert noeud(page, "sh-3").locator(".dm-workspace-handle").count() >= 8
    # 6. Zoom : l'objet de 1 px suit l'échelle de la slide, son modèle ne change pas
    page.locator("[data-tab=view]").click()
    page.locator(".dm-workspace-ribbon [aria-label='Zoom avant']").click()
    page.wait_for_function(f"document.querySelector('.dm-workspace-slide').getBoundingClientRect().width > {slide['width']} + 1")
    k = page.locator(".dm-workspace-slide").bounding_box()["width"] / slide["width"]
    assert abs(noeud(page, "sh-3").bounding_box()["width"] - b["width"] * k) < 0.5
    # 7. Création par duplication (Ctrl+D) d'un objet de 1 px : la copie garde 1 px
    selectionner(page, "sh-3"); page.keyboard.press("Control+d")
    toast(page, "dupliqué")
    enregistrer(page)
    apres = layouts(page, pid)
    assert {k: v for k, v in apres.items() if k in fin} == fin
    copies = [v for k, v in apres.items() if k not in fin]
    assert len(copies) == 1 and copies[0]["width"] == W1 and copies[0]["height"] == .15
