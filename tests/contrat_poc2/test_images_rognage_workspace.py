"""T05.24 — mode Rogner dans le vrai Workspace (Edge sans fenêtre, sans serveur) : gestes à la souris, rendu réel lu au
PIXEL, historique, rotation, zoom, déplacement, redimensionnement, duplication, copier-coller, options de l'image.

Image de test synthétique : grille de 4 × 2 cellules de couleurs différentes (400 × 200 px). Pour chaque cellule, on
calcule où son centre doit apparaître à l'écran à partir du JSON (cadre, rotation, style.crop) et on lit la couleur
réellement affichée : le rendu, la géométrie et le contrat sont ainsi vérifiés ensemble. Une cellule rognée laisse voir
le fond blanc de la slide. Règle PowerPoint vérifiée : valider un rognage ne déplace pas l'image à l'écran.
"""
from __future__ import annotations

import base64
import copy
import io

import pytest
from PIL import Image

from conftest import fixture
from test_textes_riches import element, projet, valide

COLS, ROWS = 4, 2
COULEURS = [(220, 20, 60), (255, 140, 0), (240, 200, 0), (40, 170, 60),
            (30, 120, 230), (140, 50, 200), (20, 20, 20), (0, 170, 170)]
BLANC = (255, 255, 255)
PHOTO = "el-photo"
CADRE = {"x": 0.3, "y": 0.25, "width": 0.4, "height": round(0.4 * 960 / 540 / 2, 6), "rotation": 0}   # 384 × 192 pt


def png_grille(largeur=400, hauteur=200, couleurs=COULEURS):
    im = Image.new("RGB", (largeur, hauteur))
    for r in range(ROWS):
        for c in range(COLS):
            im.paste(couleurs[r * COLS + c], (c * largeur // COLS, r * hauteur // ROWS, (c + 1) * largeur // COLS, (r + 1) * hauteur // ROWS))
    tampon = io.BytesIO()
    im.save(tampon, "PNG")
    return "data:image/png;base64," + base64.b64encode(tampon.getvalue()).decode()


GRILLE = png_grille()


def rognage(left=0, top=0, right=0, bottom=0):
    return {"left": left, "top": top, "right": right, "bottom": bottom}


def projet_photo(layout=None, style=None):
    """poc2_complet (tableaux et graphiques reliés, autres images) + une slide 1 qui ne contient que la photo."""
    p = fixture("poc2_complet.json")
    slide = copy.deepcopy(p["slides"][0])
    slide.update(slideId="sld-photo", name=None, background="#FFFFFF")
    slide["elements"] = [{"elementId": PHOTO, "kind": "image", "name": "Photo", "description": None,
                          "layout": dict(CADRE, **(layout or {})), "locked": False,
                          "detection": {"detected": False, "origin": "user-inserted"}, "bindings": [],
                          "content": {"src": GRILLE, "alt": "Grille de test", "fileName": "grille.png"},
                          "style": dict({"objectFit": "fill"}, **(style or {}))}]
    p["slides"].insert(0, slide)
    return p


@pytest.fixture
def ouvrir(workspace):
    def _ouvrir(p=None, largeur=1440, hauteur=900):
        page = workspace(p or projet_photo(), largeur, hauteur)
        page.add_style_tag(content=".dm-workspace-toasts { display: none !important; }")   # jamais devant la slide
        page.wait_for_function("() => { const i = document.querySelector('[data-dm-element-id=el-photo] img');"
                               " return !i || (i.complete && i.naturalWidth > 0); }")
        return page
    return _ouvrir


def cliquer(page, nom):
    page.click(f'.dm-workspace-ribbon button[aria-label="{nom}"]')


def choisir(page, eid=PHOTO):
    page.evaluate("id => __ws.selectElement(id)", eid)
    page.get_by_role("tab", name="Format de l'image", exact=True).click()


def rogner(page):
    cliquer(page, "Rogner")
    page.wait_for_selector(".dm-crop")


def autres(p, eid=PHOTO):
    return {e["elementId"]: e for s in p["slides"] for e in s["elements"] if e["elementId"] != eid}


# -- géométrie à l'écran ----------------------------------------------------------------------------------------

ECRAN = """a => {
  const [eid, pts] = a;
  const e = window.__ws.getProject().slides.flatMap(s => s.elements).find(x => x.elementId === eid);
  const r = document.querySelector('.dm-workspace-slide').getBoundingClientRect();
  const L = e.layout, t = (L.rotation || 0) * Math.PI / 180;
  const cx = r.left + (L.x + L.width / 2) * r.width, cy = r.top + (L.y + L.height / 2) * r.height;
  return { slide: [r.left, r.top, r.width, r.height], W: L.width * r.width, H: L.height * r.height, cos: Math.cos(t), sin: Math.sin(t),
    pts: pts.map(p => { const lx = (p[0] - 0.5) * L.width * r.width, ly = (p[1] - 0.5) * L.height * r.height;
      return [cx + lx * Math.cos(t) - ly * Math.sin(t), cy + lx * Math.sin(t) + ly * Math.cos(t)]; }) };
}"""


def cellules(page, eid=PHOTO):
    """[(point écran, (u, v) dans le cadre, couleur)] du centre de chaque cellule (ajustement « fill »)."""
    c = element(page, eid)["style"].get("crop") or rognage()
    kw, kh = 1 - c["left"] - c["right"], 1 - c["top"] - c["bottom"]
    centres = [((col + 0.5) / COLS, (row + 0.5) / ROWS, COULEURS[row * COLS + col]) for row in range(ROWS) for col in range(COLS)]
    uv = [((sx - c["left"]) / kw, (sy - c["top"]) / kh) for sx, sy, _ in centres]
    g = page.evaluate(ECRAN, [eid, uv])
    return [(xy, p, coul) for xy, p, (_, _, coul) in zip(g["pts"], uv, centres)], g


def capture(page):
    page.evaluate("() => __ws.selectElement(null)")   # ni cadre, ni poignées, ni étiquette sur l'image
    page.wait_for_timeout(50)
    return Image.open(io.BytesIO(page.screenshot())).convert("RGB")


def proche(a, b, tol=16):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def verifier_rendu(page, eid=PHOTO, masques=True):
    """Chaque cellule visible a sa couleur à sa place ; chaque cellule rognée laisse voir la slide (blanc).
    masques=False : seules les cellules visibles sont lues (image posée sur une autre)."""
    liste, g = cellules(page, eid)
    img = capture(page)
    sx, sy, sw, sh = g["slide"]
    vues = masquees = 0
    for (x, y), (u, v), couleur in liste:
        lu = img.getpixel((round(x), round(y)))
        if 0.03 < u < 0.97 and 0.03 < v < 0.97:
            assert proche(lu, couleur), ((u, v), lu, couleur)
            vues += 1
        elif masques and (u < -0.03 or u > 1.03 or v < -0.03 or v > 1.03) and sx + 2 < x < sx + sw - 2 and sy + 2 < y < sy + sh - 2:
            assert proche(lu, BLANC), ((u, v), lu, "blanc attendu (partie rognée)")
            masquees += 1
    return vues, masquees


def tirer(page, selecteur, dx, dy, etapes=8, maj=False):
    b = page.locator(selecteur).first.bounding_box()
    x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
    page.mouse.move(x, y)
    if maj:
        page.keyboard.down("Shift")
    page.mouse.down()
    for i in range(1, etapes + 1):
        page.mouse.move(x + dx * i / etapes, y + dy * i / etapes)
    page.mouse.up()
    if maj:
        page.keyboard.up("Shift")


def poignee(page, sens, fu, fv, eid=PHOTO):
    """Tire la poignée de rognage `sens` de fu × largeur et fv × hauteur du cadre d'origine, dans ses axes (pivotés)."""
    g = page.evaluate(ECRAN, [eid, []])
    dx = fu * g["W"] * g["cos"] - fv * g["H"] * g["sin"]
    dy = fu * g["W"] * g["sin"] + fv * g["H"] * g["cos"]
    tirer(page, f".dm-crop__handle[data-crop-dir={sens}]", dx, dy)


def positions_ecran(page, eid=PHOTO):
    return [xy for xy, _, _ in cellules(page, eid)[0]]


def meme_position(avant, apres, tol=1.5):
    for a, b in zip(avant, apres):
        assert abs(a[0] - b[0]) <= tol and abs(a[1] - b[1]) <= tol, (a, b)


def proche_rognage(obtenu, attendu, tol=0.012):
    obtenu = obtenu or rognage()
    assert all(abs(obtenu[k] - attendu[k]) <= tol for k in attendu), (obtenu, attendu)


# -- 1. chaque côté ; 2. plusieurs côtés --------------------------------------------------------------------------

@pytest.mark.parametrize("sens, cote, fu, fv", [("e", "right", -0.25, 0), ("w", "left", 0.25, 0),
                                                ("n", "top", 0, 0.5), ("s", "bottom", 0, -0.5)])
def test_rogner_chaque_cote_sans_deplacer_l_image(ouvrir, sens, cote, fu, fv):
    page = ouvrir()
    avant = projet(page)
    ecran_avant = positions_ecran(page)
    assert verifier_rendu(page) == (8, 0)
    choisir(page)
    rogner(page)
    poignee(page, sens, fu, fv)
    page.keyboard.press("Enter")
    page.wait_for_selector(".dm-crop", state="detached")
    e = element(page, PHOTO)
    attendu = rognage(**{cote: abs(fu or fv)})
    proche_rognage(e["style"]["crop"], attendu)
    assert e["style"]["objectFit"] == "fill" and e["content"] == avant["slides"][0]["elements"][0]["content"]
    assert e["layout"]["rotation"] == 0
    meme_position(ecran_avant, positions_ecran(page))                       # l'image ne bouge pas (PowerPoint)
    vues, masquees = verifier_rendu(page)
    assert (vues, masquees) == ((6, 2) if cote in ("left", "right") else (4, 4))
    assert autres(projet(page)) == autres(avant)
    valide(page)


def test_rogner_plusieurs_cotes_une_seule_entree_d_historique(ouvrir):
    page = ouvrir()
    avant = projet(page)
    choisir(page)
    rogner(page)
    poignee(page, "nw", 0.25, 0.5)
    poignee(page, "se", -0.25, 0)
    apercu = [float(v) for v in page.locator(".dm-crop").get_attribute("data-dm-crop").split()]   # aperçu pendant le geste
    assert all(abs(a - b) <= 1.2 for a, b in zip(apercu, (25, 50, 25, 0))), apercu
    page.keyboard.press("Enter")
    proche_rognage(element(page, PHOTO)["style"]["crop"], rognage(0.25, 0.5, 0.25, 0))
    assert verifier_rendu(page) == (2, 6)
    assert page.locator(".dm-workspace-thumb--active .dm-workspace-image-clip").count() == 1   # miniature rognée aussi
    apres = projet(page)
    page.keyboard.press("Control+z")
    assert projet(page) == avant
    page.keyboard.press("Control+y")
    assert projet(page) == apres
    valide(page)


# -- 3. limites ---------------------------------------------------------------------------------------------------

def test_poignee_tiree_au_dela_de_l_image_sans_effet(ouvrir):
    page = ouvrir()
    avant = projet(page)
    choisir(page)
    rogner(page)
    poignee(page, "e", 0.4, 0)          # vers l'extérieur : bloquée au bord de l'image
    poignee(page, "n", 0, -0.6)
    page.keyboard.press("Enter")
    assert projet(page) == avant        # rien n'a changé : aucune écriture, aucune entrée d'historique


def test_rognage_extreme_garde_au_moins_une_bande_visible(ouvrir):
    page = ouvrir()
    choisir(page)
    rogner(page)
    poignee(page, "e", -1.6, 0)         # au-delà du bord opposé
    page.keyboard.press("Enter")
    e = element(page, PHOTO)
    c = e["style"]["crop"]
    assert c["left"] == 0 and c["left"] + c["right"] <= 0.99
    assert e["layout"]["width"] >= 0.02 - 1e-4 and e["layout"]["x"] == CADRE["x"]   # taille minimale du Workspace
    valide(page)


def test_cadre_rogne_reste_dans_la_slide(ouvrir):
    """Image dont une partie masquée dépasse de la slide : le cadre agrandi s'arrête au bord de la slide."""
    page = ouvrir(projet_photo({"x": 0.02}, {"crop": rognage(left=0.5)}))
    choisir(page)
    rogner(page)
    poignee(page, "w", -1.0, 0)
    page.keyboard.press("Enter")
    e = element(page, PHOTO)
    assert abs(e["layout"]["x"]) < 1e-3 and 0 < e["style"]["crop"]["left"] < 0.5
    valide(page)


# -- 4. réouvrir ; 5. récupérer une partie masquée ------------------------------------------------------------------

def test_reouvrir_un_rognage_et_recuperer_la_partie_masquee(ouvrir):
    debut = rognage(left=0.25, right=0.25)
    page = ouvrir(projet_photo({"x": 0.4, "width": 0.2}, {"crop": debut}))
    assert verifier_rendu(page) == (4, 4)
    ecran_avant = positions_ecran(page)
    choisir(page)
    rogner(page)
    assert page.locator(".dm-crop").get_attribute("data-dm-crop") == "25 0 25 0"
    fantome, cadre = page.locator(".dm-crop__ghost").bounding_box(), page.locator(".dm-crop__frame").bounding_box()
    assert abs(fantome["width"] - 2 * cadre["width"]) < 2            # l'image entière est montrée autour du cadre
    poignee(page, "w", -0.5, 0)                                       # le cadre retrouve la colonne masquée de gauche
    page.keyboard.press("Enter")
    e = element(page, PHOTO)
    proche_rognage(e["style"]["crop"], rognage(right=0.25))
    meme_position(ecran_avant, positions_ecran(page))
    assert verifier_rendu(page) == (6, 2)


def test_glisser_l_image_sous_le_cadre(ouvrir):
    page = ouvrir(projet_photo({"x": 0.4, "width": 0.2}, {"crop": rognage(left=0.25, right=0.25)}))
    layout = element(page, PHOTO)["layout"]
    choisir(page)
    rogner(page)
    g = page.evaluate(ECRAN, [PHOTO, []])
    tirer(page, ".dm-crop__window", g["W"] * 0.5, 0)                 # l'image glisse d'une colonne vers la droite
    page.keyboard.press("Enter")
    e = element(page, PHOTO)
    proche_rognage(e["style"]["crop"], rognage(right=0.5))
    assert e["layout"] == layout                                      # le cadre ne bouge pas
    assert verifier_rendu(page) == (4, 4)


# -- 6. annuler / valider -----------------------------------------------------------------------------------------

def test_echap_annule_sans_rien_ecrire(ouvrir):
    page = ouvrir()
    avant = projet(page)
    choisir(page)
    rogner(page)
    poignee(page, "e", -0.5, 0)
    page.keyboard.press("Escape")
    page.wait_for_selector(".dm-crop", state="detached")
    assert projet(page) == avant
    assert page.locator(f"[data-dm-element-id={PHOTO}] .dm-workspace-handle").count() == 9   # poignées habituelles revenues
    assert page.locator("button[aria-label=Rogner]").get_attribute("aria-pressed") == "false"


def test_second_clic_sur_rogner_et_clic_hors_de_l_image_valident(ouvrir):
    page = ouvrir()
    choisir(page)
    rogner(page)
    assert page.locator("button[aria-label=Rogner]").get_attribute("aria-pressed") == "true"
    poignee(page, "e", -0.25, 0)
    cliquer(page, "Rogner")
    proche_rognage(element(page, PHOTO)["style"]["crop"], rognage(right=0.25))
    choisir(page)
    rogner(page)
    poignee(page, "s", 0, -0.5)
    slide = page.locator(".dm-workspace-slide").bounding_box()
    page.mouse.click(slide["x"] + 20, slide["y"] + slide["height"] - 20)   # zone vide de la slide
    page.wait_for_selector(".dm-crop", state="detached")
    proche_rognage(element(page, PHOTO)["style"]["crop"], rognage(right=0.25, bottom=0.5))
    valide(page)


def test_une_commande_du_ruban_valide_d_abord_le_rognage(ouvrir):
    page = ouvrir()
    choisir(page)
    rogner(page)
    poignee(page, "w", 0.25, 0)
    cliquer(page, "Ajuster")                       # autre commande : le rognage en cours n'est pas perdu
    e = element(page, PHOTO)
    proche_rognage(e["style"]["crop"], rognage(left=0.25))
    assert e["style"]["objectFit"] == "contain"
    page.keyboard.press("Control+z")
    assert element(page, PHOTO)["style"]["objectFit"] == "fill"   # deux entrées : le rognage, puis l'ajustement


@pytest.mark.parametrize("geste", ["PageDown", "clic droit", "miniature"])
def test_quitter_l_image_valide_le_rognage_sans_le_perdre(ouvrir, geste):
    """Comme PowerPoint : changer de slide, cliquer ailleurs (même au bouton droit) valide."""
    page = ouvrir()
    choisir(page)
    rogner(page)
    poignee(page, "e", -0.25, 0)
    if geste == "PageDown":
        page.keyboard.press("PageDown")
    elif geste == "clic droit":
        slide = page.locator(".dm-workspace-slide").bounding_box()
        page.mouse.click(slide["x"] + 20, slide["y"] + slide["height"] - 20, button="right")
        page.keyboard.press("Escape")
    elif geste == "miniature":
        page.locator(".dm-workspace-thumb").nth(1).click()
    page.wait_for_function("() => __ws.getProject().slides[0].elements[0].style.crop")
    proche_rognage(element(page, PHOTO)["style"]["crop"], rognage(right=0.25))
    assert page.locator(".dm-crop").count() == 0
    if geste in ("PageDown", "miniature"):
        assert page.evaluate("() => __ws.getSelection().slideId") != "sld-photo"   # un seul clic suffit
    page.keyboard.press("Control+z")
    assert "crop" not in element(page, PHOTO)["style"]
    valide(page)


# -- 7. rotation et zoom ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("angle", [30, -90, 180])
def test_rogner_une_image_pivotee(ouvrir, angle):
    page = ouvrir(projet_photo({"rotation": angle}))
    ecran_avant = positions_ecran(page)
    choisir(page)
    rogner(page)
    poignee(page, "e", -0.25, 0)
    poignee(page, "n", 0, 0.5)
    page.keyboard.press("Enter")
    e = element(page, PHOTO)
    proche_rognage(e["style"]["crop"], rognage(right=0.25, top=0.5))
    assert e["layout"]["rotation"] == angle
    meme_position(ecran_avant, positions_ecran(page))                 # même endroit à l'écran malgré la rotation
    vues, _ = verifier_rendu(page)
    assert vues == 3
    valide(page)


def test_rogner_avec_zoom_et_zoom_pendant_le_rognage(ouvrir):
    page = ouvrir()
    canevas = page.locator(".dm-workspace-canvas").bounding_box()
    page.mouse.move(canevas["x"] + 30, canevas["y"] + 30)
    for _ in range(2):
        page.keyboard.down("Control"); page.mouse.wheel(0, 120); page.keyboard.up("Control")   # noqa: E702
    choisir(page)
    rogner(page)
    page.mouse.move(canevas["x"] + 30, canevas["y"] + 30)
    page.keyboard.down("Control"); page.mouse.wheel(0, -120); page.keyboard.up("Control")   # noqa: E702
    page.wait_for_selector(".dm-crop")
    cadre, noeud = page.locator(".dm-crop__frame").bounding_box(), page.locator(f"[data-dm-element-id={PHOTO}]").bounding_box()
    assert abs(cadre["width"] - noeud["width"]) < 1.5 and abs(cadre["x"] - noeud["x"]) < 1.5   # le cadre suit le zoom
    poignee(page, "w", 0.5, 0)
    page.keyboard.press("Enter")
    proche_rognage(element(page, PHOTO)["style"]["crop"], rognage(left=0.5))
    assert verifier_rendu(page) == (4, 4)


# -- 8. déplacer, redimensionner, proportions ------------------------------------------------------------------------

def test_deplacer_et_redimensionner_une_image_rognee(ouvrir):
    crop = rognage(0.25, 0, 0.25, 0.5)
    page = ouvrir(projet_photo({"width": 0.2, "height": CADRE["height"] / 2}, {"crop": crop}))
    assert verifier_rendu(page) == (2, 6)
    choisir(page)
    g = page.evaluate(ECRAN, [PHOTO, []])
    noeud = page.locator(f"[data-dm-element-id={PHOTO}]").bounding_box()
    page.mouse.move(noeud["x"] + noeud["width"] / 2, noeud["y"] + noeud["height"] / 2)
    page.mouse.down(); page.mouse.move(noeud["x"] + noeud["width"] / 2 + 60, noeud["y"] + noeud["height"] / 2 + 30, steps=6); page.mouse.up()   # noqa: E702
    e = element(page, PHOTO)
    assert e["style"]["crop"] == crop and abs(e["layout"]["x"] - (CADRE["x"] + 60 / g["slide"][2])) < 2e-3
    assert verifier_rendu(page) == (2, 6)
    choisir(page)
    tirer(page, f"[data-dm-element-id={PHOTO}] .dm-workspace-handle[data-dir=e]", g["W"] * 0.5, 0)   # étirée en largeur
    e = element(page, PHOTO)
    assert e["style"]["crop"] == crop and abs(e["layout"]["width"] - 0.3) < 2e-3
    assert verifier_rendu(page)[0] == 2                                # la partie conservée suit le cadre
    choisir(page)
    cliquer(page, "Proportions d'origine")
    e = element(page, PHOTO)
    assert abs((e["layout"]["width"] * 960) / (e["layout"]["height"] * 540) - 2) < 0.01   # partie conservée 200 × 100 px
    largeur = e["layout"]["width"]
    choisir(page)
    tirer(page, f"[data-dm-element-id={PHOTO}] .dm-workspace-handle[data-dir=se]", 80, 10, maj=True)   # Maj : proportions
    e = element(page, PHOTO)
    assert e["layout"]["width"] > largeur and abs((e["layout"]["width"] * 960) / (e["layout"]["height"] * 540) - 2) < 0.02
    assert e["style"]["crop"] == crop
    valide(page)


# -- 9. dupliquer, copier-coller ----------------------------------------------------------------------------------

def test_dupliquer_et_coller_conservent_le_rognage(ouvrir):
    crop = rognage(0.25, 0, 0, 0.5)
    page = ouvrir(projet_photo(style={"crop": crop}))
    choisir(page)
    page.keyboard.press("Control+d")
    images = [e for e in projet(page)["slides"][0]["elements"] if e["kind"] == "image"]
    assert len(images) == 2 and images[1]["elementId"] != PHOTO
    assert images[1]["style"] == images[0]["style"] and images[1]["content"] == images[0]["content"]
    assert verifier_rendu(page, images[1]["elementId"], masques=False)[0] == 3
    # copie vers une AUTRE présentation par le chemin du presse-papiers (HTML du Workspace)
    choisir(page)
    html = page.evaluate("""() => { const dt = new DataTransfer();
      document.querySelector('[data-dm-element-id=el-photo]').dispatchEvent(new ClipboardEvent('copy', {clipboardData: dt, bubbles: true, cancelable: true}));
      return dt.getData('text/html'); }""")
    assert html
    autre = ouvrir(fixture("poc2_complet.json"))
    autre.evaluate("""h => { const dt = new DataTransfer(); dt.setData('text/html', h); dt.setData('text/plain', 'Photo');
      document.querySelector('.dm-workspace-slide').dispatchEvent(new ClipboardEvent('paste', {clipboardData: dt, bubbles: true, cancelable: true})); }""", html)
    colle = projet(autre)["slides"][0]["elements"][-1]
    assert colle["kind"] == "image" and colle["style"]["crop"] == crop and colle["content"]["src"] == GRILLE
    assert colle["elementId"] != PHOTO
    valide(autre)


# -- options de l'image ---------------------------------------------------------------------------------------------

def test_reinitialiser_le_rognage_rend_toute_l_image_au_meme_endroit(ouvrir):
    page = ouvrir(projet_photo({"x": 0.4, "width": 0.2}, {"crop": rognage(left=0.25, right=0.25)}))
    ecran_avant = positions_ecran(page)
    choisir(page)
    cliquer(page, "Réinitialiser le rognage")
    e = element(page, PHOTO)
    assert "crop" not in e["style"] and abs(e["layout"]["x"] - 0.3) < 1e-3 and abs(e["layout"]["width"] - 0.4) < 1e-3
    meme_position(ecran_avant, positions_ecran(page))
    assert verifier_rendu(page) == (8, 0)
    page.keyboard.press("Control+z")
    assert element(page, PHOTO)["style"]["crop"] == rognage(left=0.25, right=0.25)


def test_reinitialiser_l_image_et_ajustements_existants(ouvrir):
    page = ouvrir(projet_photo(style={"crop": rognage(top=0.5)}))
    layout = element(page, PHOTO)["layout"]
    choisir(page)
    assert page.locator('button[aria-label="Réinitialiser le rognage"]').is_enabled()
    cliquer(page, "Remplir")                    # ajustement existant appliqué à la partie conservée
    assert element(page, PHOTO)["style"] == {"objectFit": "cover", "crop": rognage(top=0.5)}
    cliquer(page, "Réinitialiser l'image")
    e = element(page, PHOTO)
    assert e["style"] == {"objectFit": "contain"} and e["layout"] == layout
    assert page.locator('button[aria-label="Réinitialiser le rognage"]').is_disabled()
    valide(page)


def test_ajuster_sur_une_image_rognee_respecte_ses_proportions(ouvrir):
    """« Ajuster » + rognage : la partie conservée (2 colonnes × 1 ligne = 2:1) est centrée dans un cadre carré."""
    page = ouvrir(projet_photo({"width": 0.2, "height": round(0.2 * 960 / 540, 6)},
                               {"objectFit": "contain", "crop": rognage(0.25, 0.5, 0.25, 0)}))
    page.wait_for_function("() => document.querySelector('[data-dm-element-id=el-photo] .dm-workspace-image-clip').style.height && Math.abs(parseFloat(document.querySelector('[data-dm-element-id=el-photo] .dm-workspace-image-clip').style.height) - 50) < 0.01")
    clip = page.locator(f"[data-dm-element-id={PHOTO}] .dm-workspace-image-clip").bounding_box()
    noeud = page.locator(f"[data-dm-element-id={PHOTO}]").bounding_box()
    assert abs(clip["width"] - noeud["width"]) < 1.5 and abs(clip["height"] - noeud["height"] / 2) < 1.5
    img = capture(page)
    for i, couleur in ((1, COULEURS[5]), (3, COULEURS[6])):           # cellules (1, 1) et (2, 1)
        x, y = noeud["x"] + noeud["width"] * i / 4, noeud["y"] + noeud["height"] / 2
        assert proche(img.getpixel((round(x), round(y))), couleur)
    assert proche(img.getpixel((round(noeud["x"] + noeud["width"] / 2), round(noeud["y"] + 8))), BLANC)


def test_remplacer_l_image_garde_le_cadre_et_retire_le_rognage(ouvrir, tmp_path):
    page = ouvrir(projet_photo(style={"crop": rognage(right=0.5)}))
    avant = element(page, PHOTO)
    autre = tmp_path / "carre.png"
    Image.new("RGB", (100, 100), (30, 120, 230)).save(autre)
    choisir(page)
    with page.expect_file_chooser() as fc:
        cliquer(page, "Remplacer l'image")
    fc.value.set_files(str(autre))
    page.wait_for_function("() => __ws.getProject().slides[0].elements[0].content.fileName === 'carre.png'")
    e = element(page, PHOTO)
    assert e["layout"] == avant["layout"] and e["elementId"] == PHOTO and e["name"] == avant["name"]
    assert "crop" not in e["style"] and e["style"]["objectFit"] == "contain"   # carré dans un cadre 2:1 : pas déformé
    assert e["content"]["src"].startswith("data:image/png;base64,") and e["content"]["alt"] == avant["content"]["alt"]
    page.keyboard.press("Control+z")
    assert element(page, PHOTO) == avant                                      # l'ancienne image est intacte
    valide(page)


def test_commandes_indisponibles_et_image_verrouillee(ouvrir):
    page = ouvrir(projet_photo())
    choisir(page)
    assert page.locator('button[aria-label="Réinitialiser le rognage"]').is_disabled()   # rien à réinitialiser
    p = projet_photo()
    p["slides"][0]["elements"][0]["locked"] = True
    verrou = ouvrir(p)
    choisir(verrou)
    assert verrou.locator("button[aria-label=Rogner]").is_disabled()
    assert "verrouillée" in verrou.locator("button[aria-label=Rogner]").get_attribute("title")


# -- 11. anciens projets ; 13. JSON invalide ; 14. identifiants et liaisons -----------------------------------------

def test_image_sans_rognage_rendu_inchange(ouvrir):
    page = ouvrir()
    n = page.locator(f"[data-dm-element-id={PHOTO}]")
    assert n.locator(".dm-workspace-image-clip").count() == 0
    assert n.locator("img.dm-workspace-image").evaluate("i => i.style.objectFit") == "fill"
    page2 = ouvrir(fixture("poc2_complet.json"))
    assert page2.locator(".dm-workspace-image-clip").count() == 0


def test_projet_au_rognage_invalide_signale_et_image_entiere(ouvrir):
    p = projet_photo(style={"crop": rognage(left=0.7, right=0.7)})
    page = ouvrir(p)
    erreurs = page.evaluate("() => window.__erreurs.map(e => JSON.stringify(e))")
    assert any("style.crop" in e for e in erreurs), erreurs
    assert page.locator(".dm-workspace-image-clip").count() == 0       # jamais un rendu absurde : image entière
    assert page.locator(f"[data-dm-element-id={PHOTO}] img.dm-workspace-image").evaluate("i => i.style.objectFit") == "fill"


def test_identifiants_liaisons_et_autres_objets_intacts(ouvrir):
    page = ouvrir()
    avant = projet(page)
    choisir(page)
    rogner(page)
    poignee(page, "sw", 0.25, -0.5)
    page.keyboard.press("Enter")
    cliquer(page, "Réinitialiser le rognage")
    cliquer(page, "Proportions d'origine")
    apres = projet(page)
    assert autres(apres) == autres(avant)
    e0, e1 = avant["slides"][0]["elements"][0], apres["slides"][0]["elements"][0]
    for cle in ("elementId", "kind", "name", "bindings", "content", "locked", "detection"):
        assert e1[cle] == e0[cle], cle
    assert [s["slideId"] for s in apres["slides"]] == [s["slideId"] for s in avant["slides"]]
    liees = [b for s in apres["slides"] for e in s["elements"] for b in e["bindings"] if b.get("seriesId")]
    assert liees == [b for s in avant["slides"] for e in s["elements"] for b in e["bindings"] if b.get("seriesId")] and liees
    valide(page)
