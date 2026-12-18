"""TASK 39 (phase 4) — guides temporaires et magnétisme pendant le déplacement.

Règles validées : seuil de 6 px à l'écran quel que soit le zoom ; cibles = bords et centres de la slide et des
autres objets (cadre englobant si tourné, verrouillés compris) ; la plus proche l'emporte, la slide à égalité ; Alt
maintenu = déplacement libre. Seule la position finale est enregistrée (un pas d'historique). Vrai serveur Trame, Edge.
"""
import math

import pytest

from banc_phase4 import boite_slide, cadre, projet_serveur, scene_lot_b, selection, trame, ws  # noqa: F401
from test_bordures_visibles_task07 import zoom
from test_personnalisation import annuler, noeud
from test_tableaux_dimensions_bordures import enregistrer

GUIDE_V, GUIDE_H = ".dm-workspace-snapguide--v", ".dm-workspace-snapguide--h"


def glisser(page, eid, dx, dy, alt=False, pendant=None):
    """Glisse l'objet de (dx, dy) px depuis son centre ; pendant(page) est appelé avant le relâcher."""
    b = noeud(page, eid).bounding_box()
    x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
    page.mouse.move(x, y)
    if alt:
        page.keyboard.down("Alt")
    page.mouse.down()
    page.mouse.move(x + dx, y + dy, steps=10)
    if pendant:
        pendant(page)
    page.mouse.up()
    if alt:
        page.keyboard.up("Alt")


def guides(page, sel):
    """Positions (%) des guides affichés."""
    return page.locator(sel).evaluate_all("gs => gs.map(g => parseFloat(g.style.left || g.style.top))")


def a(valeurs, cible):
    return any(abs(v - cible) < 1e-6 for v in valeurs)


@pytest.mark.parametrize("echelle", [0.75, 1, 1.5])
def test_centre_de_la_slide_seuil_alt_et_historique(ws, echelle):
    page, pid = scene_lot_b(ws, largeur=1920, hauteur=1200)
    zoom(page, echelle)
    W = boite_slide(page)["width"]
    noeud(page, "sh-e").click()
    vus = {}
    glisser(page, "sh-e", (0.45 - 0.05) * W + 4, 0, pendant=lambda p: vus.update(v=guides(p, GUIDE_V)))   # à 4 px du centre
    assert a(vus["v"], 50), "guide du centre de la slide affiché pendant le geste"
    assert page.locator(".dm-workspace-snapguide").count() == 0, "guides retirés au relâcher"
    enregistrer(page)
    assert cadre(projet_serveur(page, pid), "sh-e")["x"] == pytest.approx(0.45, abs=1e-9), "aimanté au centre exact"
    annuler(page)                                                                           # un seul pas
    enregistrer(page)
    assert cadre(projet_serveur(page, pid), "sh-e")["x"] == pytest.approx(0.05, abs=1e-9)
    annuler(page, "Control+y")
    enregistrer(page)
    assert cadre(projet_serveur(page, pid), "sh-e")["x"] == pytest.approx(0.45, abs=1e-9)
    noeud(page, "sh-e").click()
    vus.clear()
    glisser(page, "sh-e", 10, 0, pendant=lambda p: vus.update(v=guides(p, GUIDE_V)))      # 10 px : au-delà du seuil
    enregistrer(page)
    assert (cadre(projet_serveur(page, pid), "sh-e")["x"] - 0.45) * W == pytest.approx(10, abs=1.5) and not a(vus["v"], 50)
    glisser(page, "sh-e", -7, 0, alt=True, pendant=lambda p: vus.update(a=p.locator(".dm-workspace-snapguide").count()))   # Alt : libre
    enregistrer(page)
    assert (cadre(projet_serveur(page, pid), "sh-e")["x"] - 0.45) * W == pytest.approx(3, abs=1.5) and vus["a"] == 0


def test_objets_tourne_verrouille_multiselection(ws):
    page, pid = scene_lot_b(ws)
    b = boite_slide(page)
    W, H = b["width"], b["height"]
    depart = projet_serveur(page, pid)
    noeud(page, "sh-e").click()
    vus = {}
    glisser(page, "sh-e", 0, (0.45 - 0.66) * H + 3, pendant=lambda p: vus.update(h=guides(p, GUIDE_H)))   # haut de A, B, C (verrouillée)
    enregistrer(page)
    e = cadre(projet_serveur(page, pid), "sh-e")
    assert e["y"] == pytest.approx(0.45, abs=1e-9) and e["x"] == pytest.approx(0.05, abs=1e-9) and a(vus["h"], 45)
    d = cadre(depart, "sh-d")                                                               # bord gauche englobant de D, tournée de 30°
    r, w, h = math.radians(30), d["width"] * W, d["height"] * H
    gauche = d["x"] + d["width"] / 2 - (abs(w * math.cos(r)) + abs(h * math.sin(r))) / W / 2
    glisser(page, "sh-e", (gauche - 0.05) * W + 4, 0)
    enregistrer(page)
    assert cadre(projet_serveur(page, pid), "sh-e")["x"] == pytest.approx(gauche, abs=1e-9)
    noeud(page, "sh-a").click()                                                             # multisélection : le groupe s'aimante
    noeud(page, "sh-b").click(modifiers=["Control"])
    glisser(page, "sh-a", 0, (0.33 - 0.45) * H + 3)                                         # haut du groupe sur le bas du tableau
    enregistrer(page)
    p = projet_serveur(page, pid)
    assert cadre(p, "sh-a")["y"] == pytest.approx(0.33, abs=1e-6) and cadre(p, "sh-b")["y"] == pytest.approx(0.33, abs=1e-6)
    assert cadre(p, "sh-a")["x"] == pytest.approx(0.50, abs=1e-9) and cadre(p, "sh-b")["x"] == pytest.approx(0.65, abs=1e-9)
    assert selection(page) == ["sh-a", "sh-b"]
    annuler(page)                                                                           # le groupe en un seul pas
    enregistrer(page)
    p = projet_serveur(page, pid)
    assert cadre(p, "sh-a") == cadre(depart, "sh-a") and cadre(p, "sh-b") == cadre(depart, "sh-b")
    page.reload()
    page.wait_for_selector("[data-dm-element-id='sh-e']")
    fin = projet_serveur(page, pid)
    for s0, s1 in zip(depart["slides"], fin["slides"]):                                     # seuls des cadres ont changé
        for e0, e1 in zip(s0["elements"], s1["elements"]):
            assert {k: v for k, v in e0.items() if k != "layout"} == {k: v for k, v in e1.items() if k != "layout"}
            assert set(e0["layout"]) == set(e1["layout"]), "aucun champ JSON ajouté"
