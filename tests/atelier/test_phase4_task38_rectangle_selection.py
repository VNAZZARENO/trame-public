"""TASK 38 (phase 4) — rectangle de sélection Ctrl + glisser depuis une zone vide.

Règles validées : objets ENTIÈREMENT inclus (cadre englobant si tourné), AJOUTÉS à la sélection actuelle
(comme Ctrl + clic). Choix d'implémentation : objets verrouillés exclus (décor) ; Échap abandonne ; sans glisser, Ctrl +
clic dans le vide garde son effet d'origine. Jamais depuis un objet ni une cellule. Aucun champ JSON créé. Vrai serveur
Trame, Edge ; zooms 100 et 150 % avec défilement.
"""
from banc_phase4 import boite_slide, point, projet_serveur, scene_lot_b, selection, trame, ws  # noqa: F401
from test_bordures_visibles_task07 import zoom
from test_personnalisation import noeud

MARQUEE = ".dm-workspace-marquee"


def rectangle(page, a, b, finir=True):
    page.keyboard.down("Control")
    page.mouse.move(*point(page, *a))
    page.mouse.down()
    page.mouse.move(*point(page, *b), steps=8)
    if finir:
        page.mouse.up()
        page.keyboard.up("Control")


def test_inclusion_ajout_verrouille_tourne_et_json(ws):
    page, pid = scene_lot_b(ws)
    avant = projet_serveur(page, pid)
    rectangle(page, (0.47, 0.42), (0.93, 0.58))                         # A, B entières ; C verrouillée
    assert selection(page) == ["sh-a", "sh-b"]
    assert page.locator(MARQUEE).count() == 0, "rectangle temporaire retiré au relâcher"
    rectangle(page, (0.02, 0.62), (0.10, 0.80))                         # E à moitié : non prise, sélection gardée
    assert selection(page) == ["sh-a", "sh-b"]
    noeud(page, "sh-e").click()                                         # E seule, puis rectangle : AJOUT
    rectangle(page, (0.47, 0.42), (0.78, 0.58))
    assert selection(page) == ["sh-a", "sh-b", "sh-e"]
    rectangle(page, (0.29, 0.85), (0.43, 0.95))                         # cadre de D (non tourné) : son englobant déborde
    assert "sh-d" not in selection(page)
    rectangle(page, (0.27, 0.78), (0.46, 0.99))                         # englobant tourné inclus
    assert "sh-d" in selection(page)
    page.keyboard.down("Control")
    page.mouse.click(*point(page, 0.48, 0.30))                          # Ctrl + clic dans le vide, sans glisser : d'origine
    page.keyboard.up("Control")
    assert selection(page) == []
    page.reload()
    page.wait_for_selector("[data-dm-element-id='sh-a']")
    assert projet_serveur(page, pid) == avant, "aucun champ JSON, aucune modification"


def test_echap_cellule_objet_ctrl_clic_et_zoom(ws):
    page, pid = scene_lot_b(ws)
    noeud(page, "sh-e").click()
    rectangle(page, (0.47, 0.42), (0.93, 0.58), finir=False)
    assert page.locator(MARQUEE).count() == 1
    page.keyboard.press("Escape")                                       # Échap : rectangle abandonné
    page.mouse.up()
    page.keyboard.up("Control")
    assert page.locator(MARQUEE).count() == 0 and selection(page) == ["sh-e"]
    cell = noeud(page, "el-tab").locator("td[data-dm-row='r2'][data-dm-col='c1']").bounding_box()
    page.keyboard.down("Control")                                       # depuis une cellule : jamais de rectangle
    page.mouse.move(cell["x"] + 5, cell["y"] + 5)
    page.mouse.down()
    page.mouse.move(*point(page, 0.93, 0.58), steps=8)
    assert page.locator(MARQUEE).count() == 0
    page.mouse.up()
    page.keyboard.up("Control")
    assert "sh-a" not in selection(page)
    noeud(page, "sh-a").click()
    noeud(page, "sh-b").click(modifiers=["Control"])                    # Ctrl + clic sur un objet : inchangé
    assert selection(page) == ["sh-a", "sh-b"]
    page.keyboard.down("Control")                                       # depuis un objet + Ctrl : bascule, pas de rectangle
    page.mouse.move(*point(page, 0.55, 0.50))
    page.mouse.down()
    page.mouse.move(*point(page, 0.93, 0.60), steps=8)
    assert page.locator(MARQUEE).count() == 0
    page.mouse.up()
    page.keyboard.up("Control")
    zoom(page, 1.5)                                                     # zoom et défilement : coordonnées de la slide
    page.locator(".dm-workspace-canvas").evaluate("c => { c.scrollLeft = c.scrollWidth; c.scrollTop = c.scrollHeight; }")
    page.keyboard.press("Escape")                                       # Échap désélectionne (TASK 12)
    assert selection(page) == []
    rectangle(page, (0.63, 0.43), (0.78, 0.57))
    assert selection(page) == ["sh-b"]
    assert boite_slide(page)["width"] > 1000, "zoom 150 % effectif"
