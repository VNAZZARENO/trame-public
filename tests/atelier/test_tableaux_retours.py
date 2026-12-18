"""Retours utilisateur du 20/10 sur l'ergonomie Excel des tableaux (Edge, vraie application, données synthétiques).

Point 2 : épaisseur des bordures VISIBLE (0,5 / 1 / 2 / 3 pt), à plusieurs zooms, cellule active sans masquage.
Point 3 : style de LIGNE entière et alignement de COLONNE faciles à trouver et opérationnels (plusieurs lignes et
colonnes, priorité cellule > colonne, annuler / rétablir, rechargement). Point 4 : plus de bouton « Nouvelle » dans
Accueil, création de slide toujours possible.
"""
import math

from test_panneau_donnees import trame  # noqa: F401
from test_personnalisation import enregistrer, noeud
from test_task07_avance import atelier, el_serveur, td, valeurs_et_liaisons  # noqa: F401
from aides_ruban import choisir_couleur

R = ".dm-workspace-ribbon"


def onglet(page, nom):
    page.locator(R).get_by_role("tab", name=nom, exact=True).click()


def bouton(page, nom):
    return page.locator(R).get_by_role("button", name=nom, exact=True)


def menu(page, libelle):
    page.locator(".dm-workspace-menu:not(.dm-anim-sortie)").get_by_role("menuitem", name=libelle, exact=True).click()


def bordure(page, epaisseur, row, col, mode="Toutes les bordures"):
    td(page, row, col).click()
    onglet(page, "Accueil")
    bouton(page, "Style des bordures").click()
    menu(page, f"Épaisseur : {epaisseur} pt")
    bouton(page, "Bordures").click()
    menu(page, mode)


LARGEURS = """() => { const q = (r, c) => document.querySelector(`.dm-workspace-slide [data-dm-element-id='el-tab'] td[data-dm-row='${r}'][data-dm-col='${c}']`);
  return [['r1','c1'],['r1','c3'],['r3','c1'],['r3','c3']].map(([r, c]) => parseFloat(getComputedStyle(q(r, c)).borderLeftWidth)); }"""


# -- Point 2 : bordures -------------------------------------------------------------------------------------------------

def test_epaisseurs_de_bordure_distinctes_a_plusieurs_zooms(atelier):
    page, pid = atelier
    for ep, (r, c) in (("0,5", ("r1", "c1")), ("1", ("r1", "c3")), ("2", ("r3", "c1")), ("3", ("r3", "c3"))):
        bordure(page, ep, r, c)
    enregistrer(page)
    cs = el_serveur(page, pid, "el-tab")["style"]["cellStyles"]
    assert [cs[r][c]["borders"]["left"]["widthPt"] for r, c in (("r1", "c1"), ("r1", "c3"), ("r3", "c1"), ("r3", "c3"))] == [0.5, 1, 2, 3], "valeurs stockées exactes"
    page.keyboard.press("Escape")
    vues = {}
    onglet(page, "Affichage")
    echelle = lambda: page.evaluate("() => getComputedStyle(document.querySelector('.dm-workspace-slide')).getPropertyValue('--dm-workspace-scale')")
    vues["ajusté"] = (echelle(), page.evaluate(LARGEURS))
    bouton(page, "100 %").click()                          # paliers : 0,75 · 1 · 1,25 · 1,5
    vues["100 %"] = (echelle(), page.evaluate(LARGEURS))
    bouton(page, "Zoom arrière").click()
    vues["75 %"] = (echelle(), page.evaluate(LARGEURS))
    bouton(page, "Zoom avant").click()
    bouton(page, "Zoom avant").click()
    bouton(page, "Zoom avant").click()
    vues["150 %"] = (echelle(), page.evaluate(LARGEURS))
    assert [round(float(vues[k][0]), 2) for k in ("100 %", "75 %", "150 %")] == [1.0, 0.75, 1.5]
    for nom, (echelle, w) in vues.items():
        assert w == sorted(w), (nom, echelle, w)                       # jamais plus fin pour une épaisseur supérieure
        if nom == "75 %":   # 1 pt = 0,75 px : 2 pt (1,5 px) et 3 pt (2,25 px) tombent sur 2 px (limite physique, documentée)
            assert w[3] > w[1], (nom, echelle, w)
        else:
            assert w[3] > w[2] > w[1], (nom, echelle, w)               # 3 pt > 2 pt > 1 pt
        proche = lambda v: max(1, math.floor(v + 0.5))   # arrondi CSS round(nearest) : 4,5 → 5 ; minimum 1 px
        assert w == [proche(float(echelle) * pt) for pt in (0.5, 1, 2, 3)], (nom, echelle, w)   # pixel le plus proche
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-tab'] td")
    assert el_serveur(page, pid, "el-tab")["style"]["cellStyles"] == cs, "persistance après rechargement"


def test_cellule_active_ne_masque_pas_sa_bordure(atelier):
    page, _ = atelier
    bordure(page, "3", "r2", "c2")
    cellule = td(page, "r2", "c2")
    assert "dm-workspace-cell--active" in cellule.get_attribute("class")
    style = cellule.evaluate("n => { const g = getComputedStyle(n), a = getComputedStyle(n, '::after'); return [g.outlineStyle, a.boxShadow, g.borderLeftWidth, a.position, a.top]; }")
    assert style[0] == "none" and "inset" in style[1], "repère intérieur (pseudo-élément), pas un contour sur la bordure"
    assert style[3] == "absolute" and style[4] == "0px", "repère dans la zone de contenu, à l'intérieur des bordures"
    page.keyboard.press("Escape")
    assert cellule.evaluate("n => getComputedStyle(n).borderLeftWidth") == style[2], "même trait, sélectionnée ou non"


def test_bordures_exterieures_et_interieures_sur_une_plage(atelier):
    page, pid = atelier
    td(page, "r1", "c1").click()
    td(page, "r3", "c3").click(modifiers=["Shift"])
    onglet(page, "Accueil")
    bouton(page, "Style des bordures").click()
    menu(page, "Épaisseur : 3 pt")
    bouton(page, "Bordures").click()
    menu(page, "Bordure extérieure")
    bouton(page, "Style des bordures").click()
    menu(page, "Épaisseur : 1 pt")
    bouton(page, "Bordures").click()
    menu(page, "Bordures intérieures")
    enregistrer(page)
    cs = el_serveur(page, pid, "el-tab")["style"]["cellStyles"]
    assert cs["r1"]["c1"]["borders"]["top"]["widthPt"] == 3 and cs["r1"]["c1"]["borders"]["right"]["widthPt"] == 1
    un_pt = {"widthPt": 1, "dash": "solid", "color": "#1D2939"}
    assert cs["r2"]["c2"]["borders"] == {s: un_pt for s in ("top", "right", "bottom", "left")}   # TASK 07 : arêtes intérieures des deux côtés
    w = lambda r, c, side: float(td(page, r, c).evaluate(f"n => parseFloat(getComputedStyle(n).border{side}Width)"))
    assert w("r1", "c1", "Top") > w("r2", "c2", "Right"), "contour plus épais que l'intérieur, visible à l'écran"


# -- Point 3 : ligne entière et colonne -----------------------------------------------------------------------------------

def test_ligne_entiere_et_colonne_sur_plusieurs_lignes_et_colonnes(atelier):
    page, pid = atelier
    avant = valeurs_et_liaisons(el_serveur(page, pid, "el-tab"))
    td(page, "r1", "c1").click()
    td(page, "r2", "c2").click(modifiers=["Shift"])     # 2 lignes (r1, r2) et 2 colonnes (c1, c2)
    onglet(page, "Disposition")
    groupe = page.locator(f"{R} [role=group][aria-label='Ligne et colonne entières']")
    assert "Ligne entière" in groupe.inner_text() and "Colonne entière" in groupe.inner_text(), "intitulés visibles"
    choisir_couleur(page, "Remplissage de la ligne", "#fff4cc")
    choisir_couleur(page, "Texte de la ligne", "#1d4274")
    bouton(page, "Ligne en gras").click()
    bouton(page, "Colonne centrée").click()
    for row in ("r1", "r2"):
        for col in ("c1", "c2", "c3"):          # toute la ligne, y compris la colonne c3 hors sélection
            assert td(page, row, col).evaluate("n => n.style.background").startswith("rgb(255, 244, 204)"), (row, col)
    assert td(page, "r3", "c1").evaluate("n => n.style.background") == "", "ligne r3 inchangée"
    assert [td(page, "r3", c).evaluate("n => n.style.textAlign") for c in ("c1", "c2", "c3")] == ["center", "center", "left"]
    # priorité : une cellule alignée à part garde son alignement
    td(page, "r3", "c1").click()
    onglet(page, "Accueil")
    bouton(page, "Aligner à droite").click()
    assert td(page, "r3", "c1").evaluate("n => n.style.textAlign") == "right"
    enregistrer(page)
    e = el_serveur(page, pid, "el-tab")
    attendu = {"background": "#FFF4CC", "color": "#1D4274", "bold": True}
    assert e["style"]["rowStyles"] == {"r0": {"background": "#1D4274", "color": "#FFFFFF", "bold": True, "heightPt": 17.95}, "r1": attendu, "r2": attendu}
    assert [e["style"]["columnStyles"][c]["align"] for c in ("c1", "c2", "c3")] == ["center", "center", "left"]
    assert e["style"]["cellStyles"] == {"r0": {c: {"format": {"kind": "text", "decimals": 0, "currency": None}} for c in ("c1", "c2", "c3")}, "r3": {"c1": {"align": "right"}}}
    assert valeurs_et_liaisons(e) == avant
    # annuler / rétablir : cellule, colonne, gras de ligne
    for _ in range(3):
        page.keyboard.press("Control+z")
    assert td(page, "r1", "c1").evaluate("n => n.style.fontWeight") in ("", "400") and td(page, "r3", "c1").evaluate("n => n.style.textAlign") == "left"
    for _ in range(3):
        page.keyboard.press("Control+y")
    enregistrer(page)
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-tab'] td")
    assert el_serveur(page, pid, "el-tab")["style"] == e["style"]
    assert td(page, "r2", "c3").evaluate("n => n.style.fontWeight") == "700" and td(page, "r3", "c1").evaluate("n => n.style.textAlign") == "right"


# -- Point 4 : plus de bouton « Nouvelle » dans Accueil -------------------------------------------------------------------

def test_bouton_nouvelle_retire_creation_de_slide_conservee(atelier):
    page, pid = atelier
    onglet(page, "Accueil")
    assert bouton(page, "Nouvelle slide").count() == 0 and page.locator(R).get_by_text("Nouvelle", exact=True).count() == 0
    diapos = page.locator(f"{R} [role=group][aria-label='Diapositives']")
    assert diapos.count() == 0, "TASK 27 : Dupliquer et Supprimer la slide sont dans le menu des miniatures, aucun groupe vide"
    n = lambda: page.locator("[data-ref=thumbList] .dm-workspace-thumb").count()
    n0 = n()
    onglet(page, "Insertion")
    bouton(page, "Nouvelle slide").click()               # Insertion › Nouvelle slide
    page.locator("[data-ref=btnAddSlide]").click()        # « + » des miniatures
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+m")                      # raccourci
    assert n() == n0 + 3
