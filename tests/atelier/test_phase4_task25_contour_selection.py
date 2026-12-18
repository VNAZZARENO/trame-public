"""TASK 25 (phase 4) — contour de sélection des tableaux et graphiques : élément d'interface, jamais une bordure du document.

Défaut : en Repérage (actif par défaut), le survol de l'objet (trait indigo foncé à 3 px) l'emportait sur le contour de
sélection dès le clic, le pointeur restant sur l'objet : on voyait un trait sombre collé au tableau, pris pour sa bordure.
Correctif (CSS seul) : l'objet sélectionné garde la couleur de sélection ; tableaux et graphiques ont un contour écarté de
6 px, poignées et étiquette posées dessus. Mesures au pixel dans Edge, sur le vrai serveur (banc_phase4) : zooms 75, 100 et
150 %, bordures claires et sombres, objet tourné, multisélection ; géométrie JSON inchangée ; poignées, rotation,
annulation, rétablissement, enregistrement et rechargement.
"""
import copy
import math

import pytest

from banc_phase4 import geometries, projet_serveur, puts, trame, ws  # noqa: F401
from test_bordures_visibles_task07 import capture, rgb, trait, zoom
from test_personnalisation import annuler, noeud
from test_tableaux_dimensions_bordures import enregistrer
from test_task07_avance import elements_de_test

OR = "#CC9017"            # --dm-color-selection (thème clair)
ECART = (6, 8)            # outline-offset 6 px + trait 2 px : premier et dernier pixel du contour hors de l'objet


def elements(bord="#DFE4EA", rotation_pie=0):
    els = elements_de_test()
    els[0]["style"]["borderColor"] = bord
    els[1]["layout"]["rotation"] = rotation_pie
    return els


def choisir(page, eid):
    """Sélectionne l'objet ENTIER (tableau : Alt + clic, TASK 12) ; le pointeur reste dessus (survol)."""
    n = noeud(page, eid)
    n.evaluate("n => n.scrollIntoView({block: 'center', inline: 'center'})")   # zoomé : le contour reste dans le canevas visible
    if eid == "el-tab":
        n.locator("td").first.click(modifiers=["Alt"])
    else:
        n.click()   # centre : hors poignées, et dans la forme même tournée
    page.wait_for_function("id => document.querySelector(`[data-dm-element-id='${id}']`).classList.contains('dm-workspace-el--selected')", arg=eid)


def contour(page, eid):
    return page.evaluate("""id => { const s = getComputedStyle(document.querySelector(`.dm-workspace-slide [data-dm-element-id='${id}']`));
      return [s.outlineColor, s.outlineStyle, s.outlineWidth, s.outlineOffset]; }""", eid)


def pixels_or_a_gauche(page, eid):
    """Distances (px) à gauche du bord de l'objet, au quart de la hauteur, où l'on voit la couleur de sélection (0 = bord)."""
    img, b = capture(page), noeud(page, eid).bounding_box()
    x0, y = int(round(b["x"])), int(b["y"] + b["height"] / 4)   # au quart : loin de la poignée « w » (mi-hauteur)
    return [d for d in range(0, 13) if sum(abs(a - c) for a, c in zip(img.getpixel((x0 - d, y)), rgb(OR))) <= 60]


@pytest.mark.parametrize("echelle", [0.75, 1, 1.5])
@pytest.mark.parametrize("bord", ["#DFE4EA", "#101828"], ids=["bordure-claire", "bordure-sombre"])
def test_contour_ecarte_de_la_bordure_du_document(ws, echelle, bord):
    page, pid = ws(elements(bord))
    avant = geometries(projet_serveur(page, pid))
    zoom(page, echelle)
    for eid in ("el-tab", "el-pie"):
        choisir(page, eid)
        assert contour(page, eid) == ["rgb(204, 144, 23)", "solid", "2px", "6px"], "couleur de sélection malgré le survol"
        vus = pixels_or_a_gauche(page, eid)
        assert vus and min(vus) >= ECART[0] - 1 and max(vus) <= ECART[1] + 1, (eid, vus)   # ±1 px d'arrondi
        b, h = noeud(page, eid).bounding_box(), noeud(page, eid).locator(".dm-workspace-handle[data-dir='nw']").bounding_box()
        centre = (h["x"] + h["width"] / 2, h["y"] + h["height"] / 2)
        assert abs(centre[0] - (b["x"] - 7)) <= 1.5 and abs(centre[1] - (b["y"] - 7)) <= 1.5, "poignée posée sur le contour"
    choisir(page, "el-tab")   # le trait du document reste dessiné, tableau sélectionné (arête basse de r1/c1)
    assert trait(capture(page), noeud(page, "el-tab").locator("td[data-dm-row='r1'][data-dm-col='c1']").bounding_box(), "bottom", bord) > 0
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-tab']")
    assert geometries(projet_serveur(page, pid)) == avant, "la sélection ne touche jamais la géométrie"


def texte_visible(page, eid):
    """Mesure DOM indépendante du calcul des hauteurs : texte contenu dans chaque cellule."""
    cells = noeud(page, eid).locator('td,th').evaluate_all("""ns => ns.map(n => {
      const c=getComputedStyle(n), r=document.createRange();r.selectNodeContents(n);
      const t=r.getBoundingClientRect(), b=n.getBoundingClientRect();
      return {text:n.textContent, left:t.left-b.left-parseFloat(c.paddingLeft),
        right:b.right-t.right-parseFloat(c.paddingRight), top:t.top-b.top, bottom:b.bottom-t.bottom,
        scroll:n.scrollHeight,client:n.clientHeight};
    })""")
    assert len(cells) == 12
    assert any(c['text'] for c in cells)
    for c in cells:
        if c['text']:
            assert min(c['left'],c['right'],c['top'],c['bottom']) >= -1, c
        assert c['scroll'] <= c['client'] + 1, c


def test_poignees_rotation_multiselection_et_historique(ws):
    page, pid = ws(elements(rotation_pie=30))
    depart = projet_serveur(page, pid)
    texte_visible(page, 'el-tab')
    choisir(page, "el-tab")
    slide = page.locator('.dm-workspace-slide').bounding_box()
    se = noeud(page, "el-tab").locator(".dm-workspace-handle[data-dir='se']").bounding_box()
    page.mouse.move(se["x"] + se["width"] / 2, se["y"] + se["height"] / 2)
    page.mouse.down()
    page.mouse.move(se["x"] + 60, se["y"] + 30, steps=6)
    page.mouse.up()
    enregistrer(page)
    agrandi = geometries(projet_serveur(page, pid))["el-tab"]
    assert agrandi["width"] > depart["slides"][0]["elements"][0]["layout"]["width"], "la poignée déplacée redimensionne"
    assert {k: v for k, v in agrandi.items() if k not in ("width", "height")} == {k: v for k, v in depart["slides"][0]["elements"][0]["layout"].items() if k not in ("width", "height")}
    # Arbitrage du 30/10 : le cadre demandé est respecté et les hauteurs explicites suivent son échelle.
    attendu = copy.deepcopy(depart)
    table = attendu['slides'][0]['elements'][0]
    for key, delta, extent in [('width',60-se['width']/2,slide['width']),('height',30-se['height']/2,slide['height'])]:
        table['layout'][key] = math.floor((table['layout'][key] + delta/extent)*10000+.5)/10000
        assert agrandi[key] == table['layout'][key], 'pas de croissance supplémentaire quand le contenu tient'
    facteur = agrandi['height']/depart['slides'][0]['elements'][0]['layout']['height']
    # Fixture : police 11 pt, interligne 1,2, marges 2+2 pt et filet 0,75 pt -> minimum 17,95 pt.
    minimum = 11*1.2 + 2 + 2 + .75
    assert table['style']['rowStyles']['r0']['heightPt'] == minimum
    hauteur = math.floor(max(minimum, minimum*facteur)*10+.5)/10
    table['style']['rowStyles']['r0']['heightPt'] = hauteur
    assert hauteur >= minimum and abs(hauteur-minimum*facteur) <= .05
    assert projet_serveur(page,pid)['slides'] == attendu['slides'], 'seuls cadre et hauteur explicite mise à l’échelle changent'
    texte_visible(page,'el-tab')
    annuler(page)
    enregistrer(page)
    assert geometries(projet_serveur(page, pid)) == geometries(depart), "un Ctrl+Z rend le cadre d'origine"
    assert projet_serveur(page,pid)['slides'] == depart['slides'], 'Undo restaure aussi hauteur, contenu et styles exacts'
    annuler(page, "Control+y")
    enregistrer(page)
    assert geometries(projet_serveur(page, pid))["el-tab"] == agrandi
    assert projet_serveur(page,pid)['slides'] == attendu['slides'], 'Redo restaure exactement le tableau redimensionné'
    texte_visible(page,'el-tab')
    choisir(page, "el-pie")                                                   # objet tourné : contour et poignées tournent avec lui
    assert contour(page, "el-pie")[3] == "6px"
    rot = noeud(page, "el-pie").locator(".dm-workspace-handle--rotate").bounding_box()
    page.mouse.move(rot["x"] + 6, rot["y"] + 6)
    page.mouse.down()
    page.mouse.move(rot["x"] + 80, rot["y"] + 60, steps=8)
    page.mouse.up()
    enregistrer(page)
    tourne = geometries(projet_serveur(page, pid))["el-pie"]
    assert tourne["rotation"] != 30 and {k: tourne[k] for k in ("x", "y", "width", "height")} == {k: depart["slides"][0]["elements"][1]["layout"][k] for k in ("x", "y", "width", "height")}
    noeud(page, "el-nuage").click(position={"x": 12, "y": 12}, modifiers=["Control"])   # multisélection
    for eid in ("el-pie", "el-nuage"):
        assert contour(page, eid) == ["rgb(204, 144, 23)", "solid", "2px", "6px"]
    assert noeud(page, "el-pie").locator(".dm-workspace-handle").count() == 0, "pas de poignées en multisélection (inchangé)"
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-pie']")
    final = projet_serveur(page, pid)
    assert geometries(final)["el-pie"] == tourne and geometries(final)["el-tab"] == agrandi
    next(e for e in attendu['slides'][0]['elements'] if e['elementId']=='el-pie')['layout'] = tourne
    assert final['slides'] == attendu['slides'], 'F5 conserve cadre, hauteur admissible et rotation sans autre mutation'
    texte_visible(page,'el-tab')
    assert puts(page) and all(st == 200 for _, _, st in puts(page))


TEXTE_FORME = """[Object.assign(U.createElement('text'), {elementId: 'el-txt', name: 'txt', layout: {x: 0.05, y: 0.8, width: 0.3, height: 0.1, rotation: 0}}),
  Object.assign(U.createElement('shape'), {elementId: 'sh-rect', name: 'rect', layout: {x: 0.5, y: 0.8, width: 0.1, height: 0.1, rotation: 0}, content: {shapeType: 'rect'}})]"""


def test_texte_et_forme_gardent_leur_contour(ws):
    """Hors tableaux et graphiques : écart d'origine (3 px), poignées au bord ; couleur de sélection même survolés."""
    page, _ = ws(ajouts=TEXTE_FORME)
    for eid in ("el-txt", "sh-rect"):
        choisir(page, eid)
        assert contour(page, eid) == ["rgb(204, 144, 23)", "solid", "2px", "3px"], eid
        b, h = noeud(page, eid).bounding_box(), noeud(page, eid).locator(".dm-workspace-handle[data-dir='nw']").bounding_box()
        assert abs(h["x"] + h["width"] / 2 - b["x"]) <= 1.5, "poignées des autres objets inchangées"
