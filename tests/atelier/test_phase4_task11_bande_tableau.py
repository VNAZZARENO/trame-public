"""TASK 11 (phase 4, lot 2) — déplacer un tableau sélectionné en saisissant la bande de son contour (P15).

La bande (entre le tableau et son contour doré) vise l'objet lui-même : déplacement par le moteur existant, sans édition
de cellule ni redimensionnement de ligne, même à la hauteur d'un trait ; inactive sur un tableau verrouillé.
Test unique de non-régression ; les gestes ont aussi été faits à la main sur un vrai serveur.
"""
from banc_phase4 import cadre, projet_serveur, scene_lot_b, trame, ws  # noqa: F401
from test_personnalisation import noeud
from test_tableaux_dimensions_bordures import enregistrer


def test_bande_du_contour_deplace_sans_toucher_aux_cellules(ws):
    page, pid = scene_lot_b(ws)
    t = noeud(page, "el-tab")
    t.locator("td[data-dm-row='r2'][data-dm-col='c1']").click()
    avant = next(e for e in projet_serveur(page, pid)["slides"][0]["elements"] if e["elementId"] == "el-tab")
    r1, b = t.locator("td[data-dm-row='r1']").first.bounding_box(), t.bounding_box()
    x, y = b["x"] + b["width"] + 4, r1["y"] + r1["height"]                     # bande droite, à hauteur d'un trait de ligne
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 50, y + 30, steps=8)
    assert page.locator(".dm-workspace-el--editing").count() == 0
    page.mouse.up()
    enregistrer(page)
    apres = next(e for e in projet_serveur(page, pid)["slides"][0]["elements"] if e["elementId"] == "el-tab")
    assert apres["layout"]["x"] > avant["layout"]["x"] and (apres["layout"]["width"], apres["layout"]["height"]) == (avant["layout"]["width"], avant["layout"]["height"])
    assert {k: v for k, v in apres.items() if k != "layout"} == {k: v for k, v in avant.items() if k != "layout"}, "cellules, styles, liaisons"
    t.locator("td").first.click(button="right")                                  # verrouillé : bande inactive
    page.get_by_role("menuitem", name="Verrouiller", exact=True).click()
    b = t.bounding_box()
    page.mouse.move(b["x"] + b["width"] / 4, b["y"] - 4)
    page.mouse.down()
    page.mouse.move(b["x"] + b["width"] / 4 + 80, b["y"] + 40, steps=8)
    page.mouse.up()
    enregistrer(page)
    assert cadre(projet_serveur(page, pid), "el-tab") == apres["layout"]
