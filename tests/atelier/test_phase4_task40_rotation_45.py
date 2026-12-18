"""TASK 40 (phase 4) — rotation : accroche aux multiples de 45°.

Règles validées : active par défaut, tolérance ±3° autour de 0, 45, 90… ; tous les objets (poignée commune) ;
Maj garde ses pas de 15° ; Alt = rotation entièrement libre ; badge d'angle mis en évidence quand l'angle est accroché.
Échap annule le geste ; un seul Ctrl+Z par rotation ; tableau : seul layout.rotation change. Vrai serveur Trame, Edge.
"""
import math

import pytest

from banc_phase4 import cadre, projet_serveur, scene_lot_b, trame, ws  # noqa: F401
from test_personnalisation import annuler, noeud
from test_tableaux_dimensions_bordures import enregistrer

R = 150   # rayon du geste (px)


def tourner(page, eid, theta, alt=False, shift=False, echap=False, pendant=None):
    """Poignée de rotation glissée jusqu'à theta (objet à 0°) : (angle affiché ensuite, angle libre attendu). L'angle libre
    est celui que calcule l'atelier (écart entre le pointeur de départ et d'arrivée vus du centre) : la poignée n'est pas
    exactement à la verticale du centre, d'où un écart d'environ 1° avec theta."""
    n = noeud(page, eid)
    b = n.bounding_box()
    cx, cy = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
    h = n.locator(".dm-workspace-handle--rotate").bounding_box()
    hx, hy = h["x"] + h["width"] / 2, h["y"] + h["height"] / 2
    page.mouse.move(hx, hy)
    for k in ("Alt",) * alt + ("Shift",) * shift:
        page.keyboard.down(k)
    page.mouse.down()
    pas = 12
    for i in range(1, pas + 1):   # arc de cercle : le geste tourne réellement autour du centre
        a = math.radians(theta * i / pas)
        page.mouse.move(cx + R * math.sin(a), cy - R * math.cos(a))
    if pendant:
        pendant(page)
    if echap:
        page.keyboard.press("Escape")
    page.mouse.up()
    for k in ("Shift",) * shift + ("Alt",) * alt:
        page.keyboard.up(k)
    t = noeud(page, eid).evaluate("n => n.style.transform")
    a = math.radians(theta)
    libre = math.degrees(math.atan2(-R * math.cos(a), R * math.sin(a)) - math.atan2(hy - cy, hx - cx))
    return (float(t[len("rotate("):-len("deg)")]) if t else 0.0), ((libre + 540) % 360) - 180


def badge(page):
    b = page.locator(".dm-workspace-anglebadge")
    return b.inner_text(), "dm-workspace-anglebadge--snap" in (b.get_attribute("class") or "")


@pytest.mark.parametrize("theta,attendu", [(44, 45), (45, 45), (46, 45), (89, 90), (90, 90), (91, 90), (180, -180),
                                           (-44, -45), (-91, -90), (-133, -135), (42, None), (30, None)])
def test_accroche_45_et_rotation_libre_hors_tolerance(ws, theta, attendu):
    page, pid = scene_lot_b(ws)
    noeud(page, "sh-a").click()
    vu = {}
    angle, libre = tourner(page, "sh-a", theta, pendant=lambda p: vu.update(b=badge(p)))
    if attendu is None:                                                     # hors tolérance : libre, au dixième près
        assert angle == pytest.approx(libre, abs=0.15) and abs(angle - theta) < 3 and not vu["b"][1]
    else:
        assert abs(((libre - attendu + 540) % 360) - 180) <= 3, "le geste est bien dans la tolérance"
        assert angle == attendu and vu["b"] == (f"{attendu}°", True), vu
    enregistrer(page)
    assert cadre(projet_serveur(page, pid), "sh-a")["rotation"] == pytest.approx(attendu if attendu is not None else angle)
    annuler(page)                                                           # un seul pas par rotation
    enregistrer(page)
    assert cadre(projet_serveur(page, pid), "sh-a")["rotation"] == 0


def test_alt_maj_echap_tableau_et_rechargement(ws):
    page, pid = scene_lot_b(ws)
    depart = projet_serveur(page, pid)
    noeud(page, "sh-a").click()
    vu = {}
    angle, libre = tourner(page, "sh-a", 44, alt=True, pendant=lambda p: vu.update(b=badge(p)))   # Alt : libre, même à ±3°
    assert angle == pytest.approx(libre, abs=0.15) and angle != 45 and not vu["b"][1]
    annuler(page)
    noeud(page, "sh-a").click()
    assert tourner(page, "sh-a", 37, shift=True)[0] == 30                      # Maj : pas de 15° (inchangé)
    annuler(page)
    noeud(page, "sh-a").click()
    assert tourner(page, "sh-a", 44, echap=True)[0] == 0                       # Échap annule le geste
    enregistrer(page)
    assert projet_serveur(page, pid)["slides"] == depart["slides"]
    noeud(page, "el-tab").locator("td").first.click(modifiers=["Alt"])      # tableau entier
    assert tourner(page, "el-tab", 46)[0] == 45
    enregistrer(page)
    tab0, tab1 = (next(e for e in p["slides"][0]["elements"] if e["elementId"] == "el-tab") for p in (depart, projet_serveur(page, pid)))
    assert tab1["layout"] == {**tab0["layout"], "rotation": 45}
    assert {k: v for k, v in tab1.items() if k != "layout"} == {k: v for k, v in tab0.items() if k != "layout"}, "cellules intactes"
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-tab']")
    assert cadre(projet_serveur(page, pid), "el-tab")["rotation"] == 45
