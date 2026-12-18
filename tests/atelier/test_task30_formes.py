"""TASK 30 (P09c, T05.22) — les 15 formes de la galerie (triangles, flèches, losange, chevron…) : géométrie, édition.

Le dessin de l'atelier (workspace-render.js › OUTLINES) et celui du serveur (trame/formes.py › contour) suivent la même
géométrie : chaque polygone DESSINÉ est comparé au contour attendu pour son type et la taille de son cadre (en pt).
Test 1 : vrai import d'un PPTX (faux rendu des tests serveur) puis galerie. Test 2 : banc T05.22 (objets reliés).
"""
import io
import re

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Emu

from test_formes_rotation_styles import atelier, els, enregistrer  # noqa: F401
from test_formes_styles_avances import format_forme, intacts, style_rapide
from test_formes_t05_22 import MENU, NOUVELLES, RUBAN, choisir_focus, inserer, nouveaux
from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import annuler, noeud
from test_slides_masquees_import import importer  # noqa: F401 — import réel d'un .pptx, faux rendu
from trame.formes import contour

LIRE = "id => fetch('api/projets/' + id).then(r => r.json())"
IMPORTEES = [(MSO_SHAPE.ISOSCELES_TRIANGLE, "triangle"), (MSO_SHAPE.RIGHT_ARROW, "arrowRight"), (MSO_SHAPE.CHEVRON, "chevron"),
             (MSO_SHAPE.DIAMOND, "diamond")]


def pptx_formes():
    pres = Presentation()
    pres.slide_width, pres.slide_height = Emu(12192000), Emu(6858000)
    d = pres.slides.add_slide(pres.slide_layouts[6])
    for i, (forme, _) in enumerate(IMPORTEES):
        f = d.shapes.add_shape(forme, Emu(600000 + i * 2800000), Emu(1500000), Emu(2200000), Emu(1400000))
        f.fill.solid()                                                         # remplissage explicite : cas pris en charge
        f.fill.fore_color.rgb = RGBColor(0x24, 0x52, 0x8F)                     # (style du thème seul : réserve, rapport)
    tampon = io.BytesIO()
    pres.save(tampon)
    return tampon.getvalue()


def elements(page, pid):
    p = page.evaluate(LIRE, pid)
    return p, {e["elementId"]: e for e in p["slides"][0]["elements"]}


def conforme(page, p, e):
    """Le polygone dessiné est le contour du type de la forme, pour la taille de son cadre (tolérance 0,05 pt)."""
    w, h = e["layout"]["width"] * p["slideSize"]["widthPt"], e["layout"]["height"] * p["slideSize"]["heightPt"]
    brut = noeud(page, e["elementId"]).locator("svg.dm-workspace-shape-svg polygon").get_attribute("points")
    vus = [float(v) for v in re.findall(r"-?\d+(?:\.\d+)?", brut)]
    attendus = [v for pt in contour(e["content"]["shapeType"], w, h) for v in pt]
    assert len(vus) == len(attendus) and all(abs(a - b) <= 0.05 for a, b in zip(vus, attendus)), (e["content"]["shapeType"], vus, attendus)


def tourner_ruban(page, eid, angle):
    choisir_focus(page, eid)                                                   # formes empilées : sélection au clavier
    format_forme(page)
    champ = page.locator(f"{RUBAN} input[aria-label='Rotation (°)']")
    champ.fill(str(angle))
    champ.press("Enter")


def agrandir(page, eid, dx=50, dy=30):
    choisir_focus(page, eid)
    h = noeud(page, eid).locator(".dm-workspace-handle[data-dir='se']").bounding_box()
    page.mouse.move(h["x"] + 4, h["y"] + 4)
    page.mouse.down()
    page.mouse.move(h["x"] + 4 + dx, h["y"] + 4 + dy, steps=6)
    page.mouse.up()


# 1. Galerie complète et formes importées : géométrie conforme au type, après rotation, taille et rechargement -------
def test_quinze_formes_et_formes_importees_geometrie_conforme(importer):
    page, importe, _, _ = importer
    m = importe(pptx_formes(), "Formes.pptx")
    pid = m["projet_id"]
    p, e = elements(page, pid)
    importees = {x["content"]["shapeType"]: i for i, x in e.items() if x["kind"] == "shape"}
    assert set(importees) == {g for _, g in IMPORTEES}                         # reconnues par le convertisseur
    assert all(e[i]["detection"]["origin"] == "pptx-import" for i in importees.values())
    for i in importees.values():
        conforme(page, p, e[i])                                                # dessin importé conforme à son type
    # formes importées modifiables : taille et rotation (côte à côte, avant d'empiler les formes de la galerie)
    cibles = [importees["arrowRight"], importees["diamond"]]
    for i in cibles:
        agrandir(page, i)
        tourner_ruban(page, i, 30)
    # la galerie propose exactement les 15 formes T05.22
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator(RUBAN).get_by_role("button", name="Formes").click()
    for libelle, _ in NOUVELLES:
        assert page.locator(MENU).get_by_role("menuitem", name=libelle, exact=True).count() == 1, libelle
    page.keyboard.press("Escape")
    assert len(NOUVELLES) == 15
    galerie = {}
    for libelle, genre in NOUVELLES:
        avant = set(elements(page, pid)[1])
        inserer(page, libelle)
        enregistrer(page)
        nid = [k for k in elements(page, pid)[1] if k not in avant]
        assert len(nid) == 1, libelle
        galerie[genre] = nid[0]
    p1, e1 = elements(page, pid)
    for i in galerie.values():
        conforme(page, p1, e1[i])                                              # chaque dessin correspond à son type
    # la dernière forme insérée (au-dessus de la pile) : taille et rotation
    cibles.append(galerie["homePlate"])
    agrandir(page, galerie["homePlate"])
    tourner_ruban(page, galerie["homePlate"], 30)
    enregistrer(page)
    p2, e2 = elements(page, pid)
    base = {**{i: e[i] for i in importees.values()}, galerie["homePlate"]: e1[galerie["homePlate"]]}   # avant transformation
    for i in cibles:
        assert e2[i]["layout"]["rotation"] == 30 and e2[i]["layout"]["width"] > base[i]["layout"]["width"]
        assert e2[i]["content"] == base[i]["content"]                          # le type ne change pas
        conforme(page, p2, e2[i])
    page.reload()
    page.wait_for_selector(".dm-workspace-thumb")
    p3, e3 = elements(page, pid)
    assert e3 == e2
    for i in list(importees.values()) + list(galerie.values()):
        conforme(page, p3, e3[i])


# 2. Style, duplication (nouvel identifiant), annuler / rétablir, rechargement ; objets reliés intacts --------------
def test_style_duplication_annulation_rechargement_objets_relies_intacts(atelier):
    page, pid = atelier
    avant = els(page, pid)
    ids = {}
    for libelle in ("Hexagone", "Double flèche horizontale", "Losange"):
        deja = set(els(page, pid))
        inserer(page, libelle)
        enregistrer(page)
        ids[libelle] = [k for k in els(page, pid) if k not in deja][0]
    hexa = ids["Hexagone"]
    choisir_focus(page, hexa)
    style_rapide(page, "Sarcelle translucide")                                 # style (sans refaire TASK 29)
    enregistrer(page)
    stylee = els(page, pid)[hexa]
    assert stylee["style"] != {"fill": "#DCE6F5", "stroke": "#24528F", "strokeWidthPt": 1}
    choisir_focus(page, ids["Double flèche horizontale"])
    page.keyboard.press("Control+d")
    choisir_focus(page, hexa)
    page.keyboard.press("Control+d")
    enregistrer(page)
    e = els(page, pid)
    copies = [k for k in nouveaux(page, pid, avant) if k not in ids.values()]
    assert len(copies) == 2 and not set(copies) & set(ids.values())           # nouveaux identifiants
    par_type = {e[c]["content"]["shapeType"]: e[c] for c in copies}
    assert set(par_type) == {"hexagon", "arrowLeftRight"}
    assert par_type["hexagon"]["style"] == stylee["style"] and par_type["hexagon"]["content"] == stylee["content"]
    for c in copies:
        assert noeud(page, c).locator("svg.dm-workspace-shape-svg polygon").count() == 1
    fin = els(page, pid)
    annuler(page)                                                              # un pas par duplication
    annuler(page)
    enregistrer(page)
    assert not set(copies) & set(els(page, pid)) and els(page, pid)[hexa] == stylee
    annuler(page, "Control+y")
    annuler(page, "Control+y")
    enregistrer(page)
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{copies[0]}']")
    assert els(page, pid) == fin
    intacts(avant, els(page, pid))                                             # tableau, graphique relié, image, texte intacts
