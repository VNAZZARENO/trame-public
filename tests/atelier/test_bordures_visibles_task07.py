"""TASK 07 (phase 3, audit P13A / TM-040 à TM-042) — bordures des cellules réellement VISIBLES, mesurées au pixel dans la
vraie application Trame (Edge), sur le banc synthétique de test_task07_avance (tableau el-tab, cellule r1/c2 reliée).

Défaut corrigé : en border-collapse, une arête commune à deux cellules affichait le trait le plus épais, puis le continu,
puis celui de la cellule du haut / de gauche — pas forcément celui que l'on venait de poser. Une bordure haute ou gauche de
même épaisseur que le trait du tableau restait invisible, « Aucune bordure » laissait le trait de la voisine, et un trait
fin, en tirets ou d'une autre couleur ne s'affichait pas. Contrôles : pixels de chaque arête (couleur, présence), JSON
enregistré, annulation, rechargement, copie, et valeurs / liaisons / structure intactes.
"""
import io

from PIL import Image

from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import annuler, noeud
from test_task07_avance import atelier, el_serveur, td, valeurs_et_liaisons  # noqa: F401
from test_tableaux_excel import bouton, menu, onglet, styles_cellules
from test_tableaux_dimensions_bordures import bordures, couleur_du_crayon, crayon, enregistrer, intact
from test_formes_t05_22 import choisir_focus
from aides_ruban import RUBAN, choisir_couleur, ouvrir_palette

MAGENTA, FONCE = "#E4007C", "#1D2939"


def rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def capture(page):
    """Capture de la page une fois les menus et palettes du ruban refermés : un menu en animation de sortie peut encore
    recouvrir le tableau (mesure faussée, pas un défaut de rendu)."""
    page.wait_for_function("() => !document.querySelector('.dm-workspace-menu, .dm-palette')")
    return Image.open(io.BytesIO(page.screenshot())).convert("RGB")


def cellule(page, row, col, eid="el-tab"):
    return noeud(page, eid).locator(f"td[data-dm-row='{row}'][data-dm-col='{col}']")


def trait(img, boite, cote, hexa, tol=70):
    """Plus grand nombre de pixels de la couleur `hexa` en travers de l'arête `cote` de la boîte (9 positions le long
    de l'arête, ±6 px en travers) : 0 = aucun trait de cette couleur sur l'arête."""
    cible, meilleur = rgb(hexa), 0
    x, y, w, h = boite["x"], boite["y"], boite["width"], boite["height"]
    for k in range(1, 10):
        if cote in ("top", "bottom"):
            px, py = x + 3 + (w - 6) * k / 10, (y if cote == "top" else y + h)
            pts = [(int(px), int(round(py)) + d) for d in range(-6, 7)]
        else:
            px, py = (x if cote == "left" else x + w), y + 3 + (h - 6) * k / 10
            pts = [(int(round(px)) + d, int(py)) for d in range(-6, 7)]
        n = sum(1 for p in pts if sum(abs(a - b) for a, b in zip(img.getpixel(p), cible)) <= tol)
        meilleur = max(meilleur, n)
    return meilleur


def aretes(page, row, col, hexa, eid="el-tab"):
    img, b = capture(page), cellule(page, row, col, eid).bounding_box()
    return {c: trait(img, b, c, hexa) for c in ("top", "right", "bottom", "left")}


def zoom(page, cible):
    """Affichage › 100 %, puis Zoom arrière / avant jusqu'à l'échelle voulue (paliers 0,75 · 1 · 1,25 · 1,5)."""
    onglet(page, "Affichage")
    bouton(page, "100 %").click()
    pas = {0.75: ["Zoom arrière"], 1: [], 1.5: ["Zoom avant", "Zoom avant"]}[cible]
    for b in pas:
        bouton(page, b).click()
    echelle = page.evaluate("() => getComputedStyle(document.querySelector('.dm-workspace-slide')).getPropertyValue('--dm-workspace-scale')")
    assert round(float(echelle), 2) == cible
    onglet(page, "Accueil")


def plage(page, debut, fin):
    cellule(page, *debut).click()
    cellule(page, *fin).click(modifiers=["Shift"])


def sans_cellstyles(e):
    st = dict(e["style"])
    st.pop("cellStyles", None)
    st.pop("headerCellStyles", None)
    return st


# -- 1. Trait posé en haut / à gauche, même épaisseur que le trait du tableau -------------------------------------------

def test_trait_pose_en_haut_et_a_gauche_visible_a_epaisseur_egale_a_tous_les_zooms(atelier):
    page, pid = atelier
    avant = el_serveur(page, pid, "el-tab")
    cellule(page, "r2", "c2").click()
    onglet(page, "Accueil")
    crayon(page, "Épaisseur : 1 pt")
    crayon(page, "Trait continu")
    couleur_du_crayon(page, MAGENTA)
    bordures(page, "Bordure supérieure")
    bordures(page, "Bordure gauche")
    for z in (1, 0.75, 1.5):
        zoom(page, z)
        a = aretes(page, "r2", "c2", MAGENTA)
        # avant TASK 07 : le trait gris du bas de r1/c2 (1 px) et celui de r2/c1 l'emportaient → 0
        assert a["top"] >= 1 and a["left"] >= 1, (z, a)
        # P5-07 : le crayon actualise aussi le filet horizontal préexistant.
        assert a["right"] == 0 and a["bottom"] >= 1, (z, a)
    enregistrer(page)
    e = el_serveur(page, pid, "el-tab")
    cs = styles_cellules(e)
    pose = {"widthPt": 1, "dash": "solid", "color": MAGENTA}
    assert cs["r2"]["c2"]["borders"] == {"top": pose, "left": pose, "bottom": pose}
    assert cs["r1"]["c2"]["borders"] == {"bottom": pose} and cs["r2"]["c1"]["borders"] == {"right": pose}   # même arête, deux côtés
    intact(avant, e)
    assert sans_cellstyles(e) == sans_cellstyles(avant)


# -- 2. « Aucune bordure » efface aussi les arêtes communes ; annulation en un pas ----------------------------------------

def test_aucune_bordure_efface_les_aretes_communes_avec_annulation(atelier):
    page, pid = atelier
    avant = el_serveur(page, pid, "el-tab")
    plage(page, ("r1", "c1"), ("r3", "c3"))
    onglet(page, "Accueil")
    crayon(page, "Épaisseur : 1 pt")
    crayon(page, "Trait continu")
    couleur_du_crayon(page, FONCE)
    bordures(page, "Toutes les bordures")
    enregistrer(page)
    tout = styles_cellules(el_serveur(page, pid, "el-tab"))
    cellule(page, "r2", "c2").click()
    bordures(page, "Aucune bordure")
    a = aretes(page, "r2", "c2", FONCE)
    assert a == {"top": 0, "right": 0, "bottom": 0, "left": 0}, a     # avant TASK 07 : le trait de chaque voisine restait
    assert aretes(page, "r1", "c1", FONCE)["bottom"] >= 1             # les autres arêtes ne bougent pas
    assert aretes(page, "r3", "c3", FONCE)["top"] >= 1
    enregistrer(page)
    cs = styles_cellules(el_serveur(page, pid, "el-tab"))
    aucun = {"widthPt": 0, "dash": "solid", "color": None}
    assert cs["r2"]["c2"]["borders"] == {s: aucun for s in ("top", "right", "bottom", "left")}
    assert (cs["r1"]["c2"]["borders"]["bottom"], cs["r2"]["c1"]["borders"]["right"],
            cs["r2"]["c3"]["borders"]["left"], cs["r3"]["c2"]["borders"]["top"]) == (aucun,) * 4
    annuler(page)                                                     # un seul pas d'historique
    assert min(aretes(page, "r2", "c2", FONCE).values()) >= 1
    enregistrer(page)
    assert styles_cellules(el_serveur(page, pid, "el-tab")) == tout
    annuler(page, "Control+y")
    assert aretes(page, "r2", "c2", FONCE) == {"top": 0, "right": 0, "bottom": 0, "left": 0}
    enregistrer(page)
    intact(avant, el_serveur(page, pid, "el-tab"))


# -- 3. Aucun remplissage, blanc, couleur : même contour ; le trait n'est jamais perdu sous un fond ------------------------

def test_meme_contour_sans_remplissage_en_blanc_en_couleur_et_apres_aucun_remplissage(atelier):
    page, pid = atelier
    avant = el_serveur(page, pid, "el-tab")
    cellule(page, "r2", "c2").click()
    onglet(page, "Accueil")
    crayon(page, "Épaisseur : 2 pt")
    crayon(page, "Tirets")
    couleur_du_crayon(page, MAGENTA)
    bordures(page, "Toutes les bordures")
    sans_fond = aretes(page, "r2", "c2", MAGENTA)
    assert min(sans_fond.values()) >= 2, sans_fond
    for fond in ("#FFFFFF", "#FFF4CC", "#1D4274"):
        choisir_couleur(page, "Remplissage", fond)
        assert aretes(page, "r2", "c2", MAGENTA) == sans_fond, fond   # blanc = aucun remplissage = couleur, pour le contour
    ouvrir_palette(page, "Remplissage").get_by_role("button", name="Aucun remplissage").click()
    assert aretes(page, "r2", "c2", MAGENTA) == sans_fond
    enregistrer(page)
    e = el_serveur(page, pid, "el-tab")
    assert "background" not in styles_cellules(e)["r2"]["c2"]
    intact(avant, e)


# -- 3 bis. Repérage (activé manuellement, OFF par défaut depuis P9-01) : le liseré gauche des cellules reliées ne masque pas la bordure (garde-fou) -------

def liseret_present(page, row, col):
    """Le liseré du Repérage (2 px à l'intérieur du bord gauche) se distingue du fond de la cellule, en haut de la zone
    intérieure (sans texte)."""
    img, b = capture(page), cellule(page, row, col).bounding_box()
    y = int(b["y"] + 6)
    loin = img.getpixel((int(b["x"] + b["width"] - 12), y))
    ecart = lambda p, q: sum(abs(a - c) for a, c in zip(p, q))
    # 0 à 5 px à l'intérieur du bord : un pixel qui n'est ni le fond, ni le trait posé (magenta)
    return any(ecart(img.getpixel((int(b["x"]) + dx, y)), loin) > 30 and ecart(img.getpixel((int(b["x"]) + dx, y)), rgb(MAGENTA)) > 70
               for dx in range(0, 6))


def test_reperage_le_liseret_reste_visible_sans_masquer_la_bordure_quel_que_soit_le_remplissage(atelier):
    page, pid = atelier
    avant = el_serveur(page, pid, "el-tab")
    page.locator("[data-ref=btnDetect]").click()   # P9-01 : Repérage OFF à l'ouverture, activé ici manuellement
    assert "dm-workspace-root--detection" in page.evaluate("() => document.querySelector('.dm-workspace-root').className")
    assert liseret_present(page, "r2", "c2")                          # cellule porteuse de liaison : liseré du Repérage
    cellule(page, "r2", "c2").click()
    onglet(page, "Accueil")
    crayon(page, "Épaisseur : 2 pt")
    crayon(page, "Tirets")
    couleur_du_crayon(page, MAGENTA)
    bordures(page, "Toutes les bordures")
    for fond in (None, "#FFFFFF", "#FFF4CC", "#1D4274"):
        if fond:
            choisir_couleur(page, "Remplissage", fond)
        page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})   # sans sélection : rendu final
        a = aretes(page, "r2", "c2", MAGENTA)
        assert min(a.values()) >= 2, (fond, a)                        # trait posé visible sur les 4 côtés, liseré compris
        assert liseret_present(page, "r2", "c2"), fond
        cellule(page, "r2", "c2").click()
    enregistrer(page)
    intact(avant, el_serveur(page, pid, "el-tab"))


# -- 4. En-tête et cellule fusionnée ------------------------------------------------------------------------------------

def test_trait_fin_pointille_sous_l_en_tete_et_au_dessus_d_une_cellule_fusionnee(atelier):
    page, pid = atelier
    avant = el_serveur(page, pid, "el-tab")
    cellule(page, "r1", "c3").click()
    onglet(page, "Accueil")
    crayon(page, "Épaisseur : 1 pt")
    crayon(page, "Pointillés")
    couleur_du_crayon(page, MAGENTA)
    bordures(page, "Bordure supérieure")
    # avant TASK 07 : le trait continu de l'en-tête l'emportait sur le pointillé de même épaisseur → 0
    assert aretes(page, "r1", "c3", MAGENTA)["top"] >= 1
    plage(page, ("r3", "c1"), ("r3", "c2"))
    onglet(page, "Disposition")
    bouton(page, "Fusionner les cellules").click()
    onglet(page, "Accueil")
    crayon(page, "Trait continu")
    bordures(page, "Bordure supérieure")
    img, b = capture(page), cellule(page, "r3", "c1").bounding_box()
    assert trait(img, b, "top", MAGENTA) >= 1                         # sur toute la largeur fusionnée (9 positions)
    enregistrer(page)
    e = el_serveur(page, pid, "el-tab")
    cs = styles_cellules(e)
    assert e["style"]["cellStyles"]["r0"]["c3"]["borders"]["bottom"]["dash"] == "dotted"
    assert cs["r2"]["c1"]["borders"]["bottom"]["color"] == cs["r2"]["c2"]["borders"]["bottom"]["color"] == MAGENTA
    assert valeurs_et_liaisons(e) == valeurs_et_liaisons(avant)


# -- 5. Tableau relié : valeurs, liaisons, formats, structure intacts ; annulation, rechargement, copie -----------------

def test_tableau_relie_integrite_annulation_rechargement_et_copie(atelier):
    page, pid = atelier
    avant = el_serveur(page, pid, "el-tab")
    plage(page, ("r1", "c1"), ("r2", "c2"))                          # contient la cellule reliée r1/c2
    onglet(page, "Accueil")
    crayon(page, "Épaisseur : 2 pt")
    crayon(page, "Tirets")
    couleur_du_crayon(page, MAGENTA)
    bordures(page, "Bordure extérieure")
    enregistrer(page)
    contour = el_serveur(page, pid, "el-tab")
    crayon(page, "Épaisseur : 0,5 pt")
    crayon(page, "Pointillés")
    bordures(page, "Bordures intérieures")
    enregistrer(page)
    e = el_serveur(page, pid, "el-tab")
    intact(avant, e)                                                  # valeurs, liaisons, identifiants, contenu (fusions, colonnes)
    assert sans_cellstyles(e) == sans_cellstyles(avant)               # formats, dimensions, couleurs du tableau
    vu = aretes(page, "r1", "c2", MAGENTA)
    # Les deux changements du crayon ont immédiatement actualisé le contour.
    assert all(v >= 1 for v in vu.values()), vu
    for _ in range(3):                                                # intérieures, pointillés, épaisseur
        annuler(page)
    enregistrer(page)
    assert el_serveur(page, pid, "el-tab")["style"] == contour["style"]
    for _ in range(4):                                                # contour, couleur, tirets, épaisseur
        annuler(page)
    enregistrer(page)
    assert styles_cellules(el_serveur(page, pid, "el-tab")) == styles_cellules(avant)
    for _ in range(7):
        annuler(page, "Control+y")
    enregistrer(page)
    assert el_serveur(page, pid, "el-tab")["style"] == e["style"]
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-tab'] td")
    assert el_serveur(page, pid, "el-tab")["style"] == e["style"]
    assert aretes(page, "r1", "c2", MAGENTA) == vu                    # même rendu après rechargement
    choisir_focus(page, "el-tab")
    page.keyboard.press("Control+c")
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+v")
    page.wait_for_function("() => document.querySelectorAll('.dm-workspace-slide .dm-workspace-el--table').length === 2")
    enregistrer(page)
    p = page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)
    copie = next(x for x in p["slides"][0]["elements"] if x["kind"] == "table" and x["elementId"] != "el-tab")
    assert copie["style"]["cellStyles"] == e["style"]["cellStyles"]
    assert [[c["value"] for c in r["cells"].values()] for r in copie["content"]["rows"]] == [[c["value"] for c in r["cells"].values()] for r in e["content"]["rows"]]
    page.keyboard.press("Escape")
    vu_copie = aretes(page, "r1", "c2", MAGENTA, copie["elementId"])   # la copie (collée en décalé) s'affiche comme l'original
    assert all(v >= 1 for v in vu_copie.values()), vu_copie
