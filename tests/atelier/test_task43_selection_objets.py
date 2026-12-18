"""TASK 43 (TM-026 / 075 / 076 / 083) — sélection, alignement, répartition et panneaux contextuels : test de réception.

Même banc que T05.17-T05.19 (test_selection_alignement.atelier : formes, texte, tableau avec cellule reliée, graphique
relié au faux DataLoader). On compare les coordonnées enregistrées avant / après ET la position dessinée à l'écran.
"""
import math

from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import annuler, noeud
from test_selection_alignement import atelier, donnees_protegees, els_serveur, enregistrer, multi, organiser, vider  # noqa: F401

RUBAN = ".dm-workspace-ribbon"


def dessin(page, eid):
    """Cadre dessiné de l'objet, en fraction de la slide (comme layout)."""
    return page.evaluate("""id => { const s = document.querySelector('.dm-workspace-slide').getBoundingClientRect();
      const n = document.querySelector(`.dm-workspace-slide [data-dm-element-id='${id}']`).getBoundingClientRect();
      return [(n.left - s.left) / s.width, (n.top - s.top) / s.height, n.width / s.width, n.height / s.height]; }""", eid)


def conforme(page, e, eid, tol=0.002):
    l = e[eid]["layout"]
    assert all(abs(a - b) <= tol for a, b in zip(dessin(page, eid), (l["x"], l["y"], l["width"], l["height"]))), (eid, dessin(page, eid), l)


def ecarts(e, ids, pos, taille):
    l = sorted((e[i]["layout"] for i in ids), key=lambda x: x[pos])
    return [l[k + 1][pos] - l[k][pos] - l[k][taille] for k in range(len(l) - 1)], l


# 1. Multisélection, alignement puis répartition H et V de trois objets ; coordonnées et dessin -------------------------
def test_aligner_puis_repartir_trois_objets_coordonnees_et_dessin(atelier):
    page, pid = atelier
    avant = els_serveur(page, pid)
    h = ["shape-a", "shape-b", "shape-c"]
    multi(page, *h)
    organiser(page, "Aligner en haut (sélection)")
    organiser(page, "Distribuer horizontalement")
    enregistrer(page)
    e = els_serveur(page, pid)
    assert len({e[i]["layout"]["y"] for i in h}) == 1 and e["shape-a"]["layout"]["y"] == min(avant[i]["layout"]["y"] for i in h)
    g, l = ecarts(e, h, "x", "width")
    _, l0 = ecarts(avant, h, "x", "width")
    assert max(g) - min(g) < 1e-7 and g[0] > 0                                   # espacements égaux
    assert math.isclose(l[0]["x"], l0[0]["x"]) and math.isclose(l[-1]["x"], l0[-1]["x"])   # extrémités fixes
    # répartition verticale : texte, forme et graphique RELIÉ
    v = ["shape-b", "el-txt", "el-courbe"]
    multi(page, *v)
    organiser(page, "Distribuer verticalement")
    enregistrer(page)
    e2 = els_serveur(page, pid)
    g, l = ecarts(e2, v, "y", "height")
    _, l0 = ecarts(e, v, "y", "height")
    assert max(g) - min(g) < 1e-7 and math.isclose(l[0]["y"], l0[0]["y"]) and math.isclose(l[-1]["y"], l0[-1]["y"])
    for i in set(h) | set(v):                                                    # tailles et rotation conservées
        assert (e2[i]["layout"]["width"], e2[i]["layout"]["height"], e2[i]["layout"]["rotation"]) == \
               (avant[i]["layout"]["width"], avant[i]["layout"]["height"], avant[i]["layout"]["rotation"])
        conforme(page, e2, i)                                                    # dessin = coordonnées enregistrées
    assert donnees_protegees(e2) == donnees_protegees(avant)                     # contenus, styles, liaisons, identifiants
    autres = set(avant) - set(h) - set(v)
    assert {k: e2[k]["layout"] for k in autres} == {k: avant[k]["layout"] for k in autres}


# 2. Texte édité sans bouger ; verrou respecté ; panneaux contextuels ; annuler / rétablir ; rechargement ------------
def test_texte_edite_geometrie_stable_verrou_panneaux_annulation_rechargement(atelier):
    page, pid = atelier
    avant = els_serveur(page, pid)
    cadre = dessin(page, "el-txt")
    noeud(page, "el-txt").dblclick()                                             # édition du texte
    page.wait_for_selector("[data-dm-element-id='el-txt'] [contenteditable=true]")
    page.keyboard.press("Control+a")
    page.keyboard.type("Commentaire de gestion")
    page.keyboard.press("Enter")
    page.keyboard.type("Deuxième ligne")
    page.keyboard.press("Escape")
    enregistrer(page)
    e = els_serveur(page, pid)
    assert e["el-txt"]["content"]["text"] == "Commentaire de gestion\nDeuxième ligne"
    assert e["el-txt"]["layout"] == avant["el-txt"]["layout"]                   # ni position ni dimensions modifiées
    assert all(abs(a - b) <= 0.001 for a, b in zip(dessin(page, "el-txt"), cadre))
    # objet verrouillé dans la sélection : répartition et alignement refusés, rien ne bouge
    vider(page)
    noeud(page, "shape-c").click()
    organiser(page, "Verrouiller la position et la taille")
    multi(page, "shape-a", "shape-b", "shape-c")
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator(RUBAN).get_by_role("button", name="Organiser").click()
    menu = page.locator(".dm-workspace-menu:not(.dm-anim-sortie)")
    assert menu.get_by_role("menuitem", name="Distribuer horizontalement", exact=True).is_disabled()
    assert menu.get_by_role("menuitem", name="Aligner à gauche (sélection)", exact=True).is_disabled()
    page.keyboard.press("Escape")
    # panneaux (avant l'alignement, qui pose le graphique sur le tableau) : tableau = Données seul (sans onglet Personnaliser) ; graphique = Données et Personnaliser
    vider(page)
    noeud(page, "el-tab").locator("td").first.click()
    noeud(page, "el-tab").locator("td").first.click(modifiers=["Alt"])          # tableau entier (geste de TASK 12)
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator(RUBAN).get_by_role("button", name="Données", exact=True).click()
    panneau = page.locator(".dm-workspace-panel")
    panneau.wait_for(state="visible")
    assert page.locator("[data-ref=panelTabs]").is_hidden()
    assert page.locator("#dm-workspace-ptab-data").get_attribute("aria-selected") == "true"
    vider(page)
    noeud(page, "el-courbe").click()
    assert page.locator("[data-ref=panelTabs]").is_visible()                     # graphique : les deux onglets
    # alignement du texte édité avec le graphique relié : un pas d'annulation, liaisons intactes
    multi(page, "el-txt", "el-courbe", "shape-a")
    organiser(page, "Aligner à gauche (sélection)")
    enregistrer(page)
    aligne = els_serveur(page, pid)
    assert len({aligne[i]["layout"]["x"] for i in ("el-txt", "el-courbe", "shape-a")}) == 1
    assert aligne["el-courbe"]["bindings"] == avant["el-courbe"]["bindings"] and aligne["el-courbe"]["content"] == avant["el-courbe"]["content"]
    annuler(page)
    enregistrer(page)
    assert {k: v["layout"] for k, v in els_serveur(page, pid).items()} == {k: v["layout"] for k, v in e.items()}
    annuler(page, "Control+y")
    enregistrer(page)
    page.reload()
    page.wait_for_selector("[data-dm-element-id='shape-a']")
    fin = els_serveur(page, pid)
    assert {k: v["layout"] for k, v in fin.items() if k != "shape-c"} == {k: v["layout"] for k, v in aligne.items() if k != "shape-c"}
    assert fin["shape-c"]["locked"] is True and fin["shape-c"]["layout"] == avant["shape-c"]["layout"]
    assert fin["el-txt"]["content"]["text"] == "Commentaire de gestion\nDeuxième ligne"
    assert {k: (v["content"], v["bindings"]) for k, v in fin.items() if k != "el-txt"} == \
           {k: (v["content"], v["bindings"]) for k, v in avant.items() if k != "el-txt"}
