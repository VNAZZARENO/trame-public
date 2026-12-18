"""Phase 3 — poignées de l'objet sélectionné recouvertes par un objet placé au-dessus (vraie application, Edge).

Chaque objet a son z-index (ordre de la slide) et ses poignées restent dans son empilement : un objet du dessus les
recouvrait, et le geste visait l'objet du dessus (déplacé, sélectionné). Correctif (workspace.js › coveredHandle) :
priorité de la poignée de la sélection, trouvée par sa géométrie, sans changer l'ordre des objets.
1. Interaction : forme, tableau et graphique sélectionnés sous un autre objet ; poignée prioritaire, redimensionnement,
   sélection gardée, objet du dessus et ordre intacts.
2. Non-régression : poignée non recouverte, sélection et déplacement d'un autre objet, Annuler / Rétablir,
   enregistrement, rechargement ; géométrie, contenus et liaisons intacts.
"""
from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import annuler, enregistrer, noeud
from test_task07_avance import CREER, _el, elements_de_test, serveur

import pytest


def rect(eid, layout, couleur):
    return _el(eid, "shape", layout, {"shapeType": "rect"}, {"fill": couleur, "stroke": None, "strokeWidthPt": 0}, [])


@pytest.fixture
def superposes(navigateur, trame):  # noqa: F811
    """Rectangle A, tableau (cellule reliée) et graphique, chacun recouvert à son coin bas-droit par un rectangle du dessus."""
    tab, _, _, _, courbe = elements_de_test()
    tab["layout"] = dict(tab["layout"], x=0.05, y=0.55, width=0.3, height=0.3)
    courbe["layout"] = dict(courbe["layout"], x=0.5, y=0.5, width=0.3, height=0.3)
    elements = [rect("el-a", (0.05, 0.05, 0.25, 0.3), "#24528F"), tab, courbe,
                rect("el-b", (0.25, 0.3, 0.2, 0.2), "#96174B"),            # au-dessus du coin bas-droit de A
                rect("el-c", (0.3, 0.8, 0.15, 0.15), "#028282"),           # au-dessus du coin bas-droit du tableau
                rect("el-d", (0.75, 0.75, 0.15, 0.15), "#CC9017")]         # au-dessus du coin bas-droit du graphique
    contexte = navigateur.new_context(viewport={"width": 1600, "height": 950})
    contexte.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = contexte.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{trame}/donnees")
    page.wait_for_function("window.DeckMaker && DeckMaker.utils")
    pid = page.evaluate(CREER, elements)
    page.goto(f"{trame}/projets/{pid}")
    page.wait_for_selector("[data-dm-element-id='el-d']")
    yield page, pid
    contexte.close()
    assert not erreurs, f"Erreurs JavaScript : {erreurs}"


def centre(page, eid, sel=".dm-workspace-handle[data-dir='se']"):
    b = noeud(page, eid).locator(sel).bounding_box()
    return b["x"] + b["width"] / 2, b["y"] + b["height"] / 2


def dessus(page, x, y):
    return page.evaluate("([x, y]) => { const n = document.elementFromPoint(x, y).closest('[data-dm-element-id]'); return n && n.getAttribute('data-dm-element-id'); }", [x, y])


def glisser(page, x, y, dx, dy):
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + dx, y + dy, steps=5)
    page.mouse.up()


def selectionne(page, eid):
    return "dm-workspace-el--selected" in noeud(page, eid).get_attribute("class")


def ordre(p):
    return [e["elementId"] for e in p["slides"][0]["elements"]]


def test_poignee_recouverte_prioritaire_forme_tableau_graphique(superposes):
    page, pid = superposes
    avant = serveur(page, pid)
    for cible, dessus_id, choisir in (("el-a", "el-b", lambda: noeud(page, "el-a").click(position={"x": 15, "y": 15})),
                                      ("el-tab", "el-c", lambda: noeud(page, "el-tab").locator("td").first.click()),
                                      ("el-courbe", "el-d", lambda: noeud(page, "el-courbe").click(position={"x": 30, "y": 30}))):
        choisir()
        assert selectionne(page, cible)
        x, y = centre(page, cible)
        assert dessus(page, x, y) == dessus_id, "la poignée est bien recouverte (ordre visuel inchangé)"
        page.mouse.move(x - 3, y - 3)
        page.mouse.move(x, y)                                                # survol : curseur de redimensionnement
        assert page.locator(".dm-workspace-slide").evaluate("n => n.style.cursor") == "nwse-resize"
        b0 = noeud(page, cible).bounding_box()
        glisser(page, x, y, 50, 30)
        b1 = noeud(page, cible).bounding_box()
        assert b1["width"] > b0["width"] + 40 and b1["height"] > b0["height"] + 20 and (b1["x"], b1["y"]) == (b0["x"], b0["y"])
        assert selectionne(page, cible) and not selectionne(page, dessus_id), "sélection gardée"
    enregistrer(page)
    apres = serveur(page, pid)
    assert ordre(apres) == ordre(avant), "ordre des objets inchangé"
    par_id = lambda p: {e["elementId"]: e for e in p["slides"][0]["elements"]}
    a, b = par_id(avant), par_id(apres)
    for eid in ("el-b", "el-c", "el-d"):
        assert b[eid] == a[eid], f"{eid} (au-dessus) intact"
    for eid in ("el-a", "el-tab", "el-courbe"):
        assert b[eid]["layout"]["width"] > a[eid]["layout"]["width"] and b[eid]["content"] == a[eid]["content"] and b[eid]["bindings"] == a[eid]["bindings"]


def test_non_regression_poignee_libre_autre_objet_annuler_rechargement(superposes):
    page, pid = superposes
    avant = serveur(page, pid)
    noeud(page, "el-a").click(position={"x": 15, "y": 15})
    x, y = centre(page, "el-a", ".dm-workspace-handle[data-dir='nw']")     # poignée non recouverte
    glisser(page, x, y, -20, -10)
    noeud(page, "el-b").click(position={"x": 60, "y": 60})                  # autre objet, hors des poignées de A
    assert selectionne(page, "el-b") and not selectionne(page, "el-a")
    b0 = noeud(page, "el-b").bounding_box()
    glisser(page, b0["x"] + 60, b0["y"] + 60, 40, 25)                         # déplacement de B
    assert abs(noeud(page, "el-b").bounding_box()["x"] - (b0["x"] + 40)) < 2
    x, y = centre(page, "el-b", ".dm-workspace-handle[data-dir='e']")       # poignée de B (au-dessus) : normale
    glisser(page, x, y, 30, 0)
    enregistrer(page)
    e1 = serveur(page, pid)
    par_id = lambda p: {e["elementId"]: e for e in p["slides"][0]["elements"]}
    a, b = par_id(avant), par_id(e1)
    assert b["el-a"]["layout"]["width"] > a["el-a"]["layout"]["width"] and b["el-a"]["layout"]["x"] < a["el-a"]["layout"]["x"]
    assert b["el-b"]["layout"]["x"] > a["el-b"]["layout"]["x"] and b["el-b"]["layout"]["width"] > a["el-b"]["layout"]["width"]
    for eid in ("el-tab", "el-courbe", "el-c", "el-d"):
        assert b[eid] == a[eid], f"{eid} intact"
    assert ordre(e1) == ordre(avant)
    for _ in range(3):
        annuler(page)                                                        # trois gestes annulés
    enregistrer(page)
    assert serveur(page, pid)["slides"] == avant["slides"], "Annuler rend la slide exacte"
    for _ in range(3):
        annuler(page, "Control+y")
    enregistrer(page)
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-d']")
    assert serveur(page, pid)["slides"] == e1["slides"], "Rétablir + rechargement : état enregistré exact"
