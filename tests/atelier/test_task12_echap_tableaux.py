"""Phase 3, TASK 12 — Échap ne sélectionne plus le tableau entier, dans la vraie application Trame (Edge), données synthétiques.

1. Échap en édition : la saisie se termine (annulée depuis P8-08), la cellule reste sélectionnée ; un second Échap,
   ou Échap sur une plage, désélectionne (règle commune) ; jamais « Tableau entier » ; valeurs et liaisons intactes.
2. Non-régression : menu contextuel fermé, déplacement et redimensionnement interrompus, tableau entier par son contour
   (poignée) et par Alt + clic, tableau verrouillé ; aucun objet supprimé ni modifié.
"""
from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import noeud
from test_task07_avance import atelier, el_serveur, serveur, td, valeurs_et_liaisons  # noqa: F401
from test_tableaux_excel import menu, onglet, selection, statut
from test_tableaux_dimensions_bordures import enregistrer
from aides_ruban import RUBAN

MENU_OUVERT = ".dm-workspace-menu:not([aria-hidden=true]):not(.dm-anim-sortie)"


def en_edition(page):
    return page.locator(".dm-workspace-slide [contenteditable]").count() > 0


def test_echap_quitte_l_edition_sans_selectionner_le_tableau_entier(atelier):
    page, pid = atelier
    avant = el_serveur(page, pid, "el-tab")
    td(page, "r2", "c1").dblclick()                                      # édition sans changement, puis Échap
    page.keyboard.press("Escape")
    assert not en_edition(page) and selection(page) == {"cells": ["r2/c1"], "active": "r2/c1"}
    assert "Tableau entier" not in statut(page)
    td(page, "r3", "c3").dblclick()
    page.keyboard.press("Control+a")
    page.keyboard.type("Note")
    page.keyboard.press("Escape")                                        # un seul effet : fin de saisie, cellule gardée
    assert not en_edition(page) and selection(page)["active"] == "r3/c3" and "Tableau entier" not in statut(page)
    page.keyboard.press("Escape")                                        # second Échap : désélection (avant : tableau entier)
    assert "Aucune sélection" in statut(page) and selection(page)["cells"] == []
    td(page, "r1", "c1").click()
    td(page, "r2", "c2").click(modifiers=["Shift"])                      # plage (contient la cellule reliée r1/c2)
    assert selection(page)["cells"] == ["r1/c1", "r1/c2", "r2/c1", "r2/c2"]
    page.keyboard.press("Escape")
    assert "Aucune sélection" in statut(page) and "Tableau entier" not in statut(page)
    enregistrer(page)
    e = el_serveur(page, pid, "el-tab")
    assert e["content"]["rows"][3]["cells"]["c3"]["value"] != "Note"     # P8-08 : Échap annule la saisie (8 - PHASE 8.md, N°8)
    assert e == avant, "valeurs, liaisons, formats, géométrie et identifiants intacts"


def test_non_regression_menu_glisser_contour_et_verrou(atelier):
    page, pid = atelier
    avant = serveur(page, pid)
    tab0 = el_serveur(page, pid, "el-tab")
    td(page, "r2", "c2").click(button="right")                           # menu contextuel : Échap le ferme, rien d'autre
    page.locator(MENU_OUVERT).wait_for()
    page.keyboard.press("Escape")
    page.wait_for_function(f"() => !document.querySelector('{MENU_OUVERT}')")
    assert selection(page)["active"] == "r2/c2"
    poignee = noeud(page, "el-tab").locator(".dm-workspace-handle--move")
    poignee.click()                                                      # contour : tableau entier, sélection volontaire
    assert "Tableau entier" in statut(page)
    cadre = noeud(page, "el-tab").bounding_box()
    for cible in (".dm-workspace-handle--move", ".dm-workspace-handle[data-dir='se']"):   # déplacement, redimensionnement
        b = noeud(page, "el-tab").locator(cible).bounding_box()
        page.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
        page.mouse.down()
        page.mouse.move(b["x"] + 80, b["y"] + 60, steps=6)
        page.keyboard.press("Escape")                                    # geste abandonné
        page.mouse.up()
        assert noeud(page, "el-tab").bounding_box() == cadre and "Tableau entier" in statut(page)
    td(page, "r1", "c1").click()
    td(page, "r1", "c3").click(modifiers=["Alt"])                        # Alt + clic : tableau entier
    assert "Tableau entier" in statut(page) and selection(page)["cells"] == []
    onglet(page, "Accueil")
    page.locator(RUBAN).get_by_role("button", name="Organiser").click()
    menu(page, "Verrouiller la position et la taille")
    td(page, "r3", "c1").click()                                         # verrouillé : cellules et Échap inchangés
    assert selection(page)["active"] == "r3/c1"
    page.keyboard.press("Escape")
    assert "Aucune sélection" in statut(page)
    enregistrer(page)
    apres = serveur(page, pid)
    tab = el_serveur(page, pid, "el-tab")
    assert tab["locked"] is True and {**tab, "locked": False} == tab0, "seul le verrou a changé"
    assert valeurs_et_liaisons(tab) == valeurs_et_liaisons(tab0)
    ids = lambda p: [[e["elementId"] for e in s["elements"]] for s in p["slides"]]
    assert ids(apres) == ids(avant), "aucun objet supprimé ni déplacé dans l'ordre"
    autres = lambda p: [e for s in p["slides"] for e in s["elements"] if e["elementId"] != "el-tab"]
    assert autres(apres) == autres(avant), "aucun autre objet modifié"
