"""Phase 3, TASK 16 — commandes de sélection et de mise en forme des tableaux (TM-030/043/046/047/053/057).

Vraie application Trame (Edge), banc TASK 07 : tableau el-tab 3 × 3, cellule r1/c2 reliée au faux DataLoader.
1. Sélection et mise en forme : Ctrl + clic disjoint, gras, état « mixte » sans changer la sélection, alignements
   horizontal et vertical, style de ligne entière (autres lignes intactes), Annuler / Rétablir.
2. Couleurs et persistance : texte, fond, bordure ; dernière couleur mémorisée PAR famille et réappliquée d'un clic,
   y compris après rechargement ; enregistrement ; valeurs, liaisons, formats et dimensions intacts.
"""
from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import annuler
from test_task07_avance import atelier, el_serveur, td, valeurs_et_liaisons  # noqa: F401
from test_tableaux_excel import bouton, onglet, selection, styles_cellules
from test_tableaux_dimensions_bordures import bordures, couleur_du_crayon, enregistrer
from aides_ruban import RUBAN, choisir_couleur


def intact(avant, apres):
    """Ce qu'aucune mise en forme ne doit toucher : valeurs, liaisons, identifiants, formats, fusions, dimensions."""
    assert valeurs_et_liaisons(apres) == valeurs_et_liaisons(avant) and apres["bindings"] == avant["bindings"]
    assert apres["content"] == avant["content"] and apres["layout"] == avant["layout"] and apres["elementId"] == avant["elementId"]
    assert {c: s["format"] for c, s in apres["style"]["columnStyles"].items()} == {c: s["format"] for c, s in avant["style"]["columnStyles"].items()}


def calcul(page, row, col, prop):
    return td(page, row, col).evaluate(f"n => getComputedStyle(n).{prop}")


def pastille(page, libelle):
    return page.locator(f"{RUBAN} .dm-workspace-color[aria-label='{libelle}'] .dm-workspace-color__swatch").evaluate("n => getComputedStyle(n).backgroundColor")


def test_selection_disjointe_gras_mixte_alignements_et_ligne_entiere(atelier):
    page, pid = atelier
    avant = el_serveur(page, pid, "el-tab")
    td(page, "r1", "c1").click()
    td(page, "r3", "c3").click(modifiers=["Control"])                    # TM-030 : deux plages disjointes
    assert selection(page)["cells"] == ["r1/c1", "r3/c3"]
    onglet(page, "Accueil")
    bouton(page, "Gras").click()
    assert [calcul(page, r, c, "fontWeight") for r, c in (("r1", "c1"), ("r3", "c3"), ("r2", "c2"))] == ["700", "700", "400"]
    td(page, "r1", "c1").click()
    td(page, "r1", "c2").click(modifiers=["Shift"])                      # TM-046 : gras + normal (dont la cellule reliée)
    assert bouton(page, "Gras").get_attribute("aria-pressed") == "mixed"
    assert selection(page)["cells"] == ["r1/c1", "r1/c2"], "l'état mixte ne change pas la sélection"
    bouton(page, "Gras").click()                                         # mixte → gras partout, comme Excel
    assert calcul(page, "r1", "c2", "fontWeight") == "700" and bouton(page, "Gras").get_attribute("aria-pressed") == "true"
    td(page, "r2", "c2").click()                                         # TM-043 : alignements horizontal et vertical
    bouton(page, "Centrer").click()
    bouton(page, "Aligner en bas").click()
    assert (calcul(page, "r2", "c2", "textAlign"), calcul(page, "r2", "c2", "verticalAlign")) == ("center", "bottom")
    td(page, "r3", "c2").click()                                         # TM-047 : ligne entière
    onglet(page, "Disposition")
    bouton(page, "Ligne en gras").click()
    choisir_couleur(page, "Remplissage de la ligne", "#DCE6F5")
    assert [calcul(page, "r3", c, "fontWeight") for c in ("c1", "c2")] == ["700", "700"] and calcul(page, "r2", "c1", "fontWeight") == "400"
    enregistrer(page)
    e = el_serveur(page, pid, "el-tab")
    cs = styles_cellules(e)
    assert cs["r1"] == {"c1": {"bold": True}, "c2": {"bold": True}} and cs["r3"]["c3"] == {"bold": True}
    assert cs["r2"] == {"c2": {"align": "center", "verticalAlign": "bottom"}}
    assert e["style"].get("rowStyles") == {**avant["style"]["rowStyles"], "r3": {"bold": True, "background": "#DCE6F5"}}, "seule la ligne visée a un style"
    intact(avant, e)
    annuler(page)                                                        # un pas : le remplissage de la ligne
    enregistrer(page)
    assert el_serveur(page, pid, "el-tab")["style"].get("rowStyles") == {**avant["style"]["rowStyles"], "r3": {"bold": True}}
    annuler(page, "Control+y")
    enregistrer(page)
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-tab']")
    assert el_serveur(page, pid, "el-tab") == e and calcul(page, "r2", "c2", "verticalAlign") == "bottom"


def test_couleurs_texte_fond_bordure_memoire_par_famille_et_rechargement(atelier):
    page, pid = atelier
    avant = el_serveur(page, pid, "el-tab")
    td(page, "r2", "c1").click()
    onglet(page, "Accueil")
    choisir_couleur(page, "Couleur du texte", "#96174b")
    choisir_couleur(page, "Remplissage", "#ffeeaa")
    couleur_du_crayon(page, "#028282")
    bordures(page, "Bordure gauche")                                     # bord extérieur (arêtes partagées : TASK 07)
    assert (calcul(page, "r2", "c1", "color"), calcul(page, "r2", "c1", "backgroundColor")) == ("rgb(150, 23, 75)", "rgb(255, 238, 170)")
    assert calcul(page, "r2", "c1", "borderLeftColor") == "rgb(2, 130, 130)"
    # TM-057 : chaque famille garde SA dernière couleur, réappliquée d'un clic sur la partie principale
    assert (pastille(page, "Couleur du texte"), pastille(page, "Remplissage")) == ("rgb(150, 23, 75)", "rgb(255, 238, 170)")
    td(page, "r1", "c2").click()                                         # cellule reliée : mise en forme seule
    bouton(page, "Couleur du texte").click()
    bouton(page, "Remplissage").click()
    assert (calcul(page, "r1", "c2", "color"), calcul(page, "r1", "c2", "backgroundColor")) == ("rgb(150, 23, 75)", "rgb(255, 238, 170)")
    enregistrer(page)
    page.reload()                                                        # rafraîchissement : couleurs et mémoire conservées
    page.wait_for_selector("[data-dm-element-id='el-tab']")
    assert (calcul(page, "r2", "c1", "color"), calcul(page, "r2", "c1", "borderLeftColor")) == ("rgb(150, 23, 75)", "rgb(2, 130, 130)")
    td(page, "r3", "c3").click()
    onglet(page, "Accueil")
    assert (pastille(page, "Couleur du texte"), pastille(page, "Remplissage")) == ("rgb(150, 23, 75)", "rgb(255, 238, 170)")
    bouton(page, "Remplissage").click()
    assert calcul(page, "r3", "c3", "backgroundColor") == "rgb(255, 238, 170)" and calcul(page, "r3", "c3", "color") != "rgb(150, 23, 75)"
    enregistrer(page)
    e = el_serveur(page, pid, "el-tab")
    cs = styles_cellules(e)
    assert (cs["r2"]["c1"]["color"], cs["r2"]["c1"]["background"], cs["r2"]["c1"]["borders"]["left"]["color"]) == ("#96174B", "#FFEEAA", "#028282")
    assert cs["r1"]["c2"] == {"color": "#96174B", "background": "#FFEEAA"} and cs["r3"]["c3"] == {"background": "#FFEEAA"}
    intact(avant, e)
