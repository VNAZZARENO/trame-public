"""TASK 24 (P08, TM-013) — menu contextuel des miniatures de slides : ouverture, fermeture, bonne cible, intégrité.

Vraie application (Edge), projet « Cible » de T05.28 (5 slides « Cib A » à « Cib E », graphique et tableau reliés aux
séries fictives du faux DataLoader). Vérifie le rendu, le JSON enregistré, l'annulation et le rechargement.
"""
from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import enregistrer
from test_slides_lot_a import (annuler, article, active, assert_uniques, banc, choisies, mini, ordre,  # noqa: F401
                               sans_identites, serveur)

MENU = ".dm-workspace-menu:not(.dm-anim-sortie)"


def confirmer(page, bouton="Supprimer"):
    page.locator(".dm-workspace-overlay:not(.dm-anim-sortie) .dm-workspace-dialog").get_by_role("button", name=bouton, exact=True).click()


def commande(page, i, libelle):
    mini(page, i).click(button="right")
    article(page, libelle).click()


def par_id(projet):
    return {s["slideId"]: s for s in projet["slides"]}


# 1. Ouverture, fermeture, bonne slide ciblée ; renommer, dupliquer, supprimer ---------------------------------
def test_menu_ouverture_fermeture_et_actions_sur_la_bonne_slide(banc):
    page, ids, _ = banc
    avant = serveur(page, ids["cible"])
    mini(page, 2).click(button="right")
    assert page.locator(MENU).is_visible() and active(page) == "sld-3" and choisies(page) == ["sld-3"]
    page.keyboard.press("Escape")                                              # Échap ferme le menu, sans rien changer
    page.locator(MENU).wait_for(state="detached")
    mini(page, 2).click(button="right")
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})     # clic extérieur
    page.locator(MENU).wait_for(state="detached")
    # renommer la 4e slide
    commande(page, 3, "Renommer la slide…")
    champ = page.locator(".dm-workspace-overlay:not(.dm-anim-sortie) #dm-workspace-dialog-input")
    assert champ.input_value() == "Cib D"
    champ.fill("Renommée")
    champ.press("Enter")
    page.locator(MENU).wait_for(state="detached")                              # l'action ferme le menu
    # dupliquer la slide renommée : copie juste après, nouvelles identités, même contenu
    commande(page, 3, "Dupliquer la slide")
    assert len(ordre(page)) == 6 and ordre(page)[3] == "sld-4" and ordre(page)[4] not in avant["slides"]
    # supprimer la 2e slide (confirmation) : seule elle disparaît
    commande(page, 1, "Supprimer la slide")
    confirmer(page)
    enregistrer(page)
    apres = serveur(page, ids["cible"])
    o = [s["slideId"] for s in apres["slides"]]
    assert o[:3] == ["sld-1", "sld-3", "sld-4"] and o[4] == "sld-5" and "sld-2" not in o
    assert apres["slides"][2]["name"] == "Renommée"
    assert sans_identites(apres["slides"][3]) == sans_identites(apres["slides"][2])     # la copie
    assert_uniques(apres)
    av = par_id(avant)
    for sid in ("sld-1", "sld-3", "sld-5"):                                    # slides non visées : strictement intactes
        assert par_id(apres)[sid] == av[sid]
    assert {k: v for k, v in par_id(apres)["sld-4"].items() if k != "name"} == {k: v for k, v in av["sld-4"].items() if k != "name"}


# 2. Première / dernière, sélection multiple, annuler / rétablir, enregistrement et rechargement ----------------
def test_premiere_derniere_groupe_annulation_et_rechargement(banc):
    page, ids, _ = banc
    avant = serveur(page, ids["cible"])
    mini(page, 0).click(button="right")
    assert article(page, "Monter").is_disabled() and not article(page, "Descendre").is_disabled()
    page.keyboard.press("Escape")
    mini(page, 4).click(button="right")
    assert article(page, "Descendre").is_disabled() and not article(page, "Monter").is_disabled()
    page.keyboard.press("Escape")
    # groupe 2 + 4 : clic droit dans le groupe = commandes du groupe ; renommer réservé à une seule slide
    mini(page, 1).click()
    mini(page, 3).click(modifiers=["Control"])
    mini(page, 3).click(button="right")
    assert choisies(page) == ["sld-2", "sld-4"]
    assert article(page, "Supprimer les 2 slides").count() == 1 and article(page, "Renommer la slide…").is_disabled()
    article(page, "Arrière-plan des 2 slides…").click()
    page.locator(".dm-palette .dm-palette__sw[data-color='#F2F4F7']").first.click()
    page.keyboard.press("Escape")
    # clic droit hors du groupe : seule cette slide est visée
    mini(page, 4).click(button="right")
    assert choisies(page) == ["sld-5"] and article(page, "Supprimer la slide").count() == 1
    page.keyboard.press("Escape")
    # groupe de nouveau, suppression des 2 ; puis la première slide seule
    mini(page, 1).click()
    mini(page, 3).click(modifiers=["Control"])
    commande(page, 3, "Supprimer les 2 slides")
    confirmer(page)
    commande(page, 0, "Supprimer la slide")
    confirmer(page)
    enregistrer(page)
    fin = serveur(page, ids["cible"])
    assert [s["slideId"] for s in fin["slides"]] == ["sld-3", "sld-5"]
    assert fin["slides"] == [avant["slides"][2], avant["slides"][4]]           # éléments et liaisons intacts
    # annuler : 3 pas (2 suppressions et l'arrière-plan) ramènent exactement l'état d'origine ; rétablir : l'état final
    for _ in range(3):
        annuler(page)
    enregistrer(page)
    assert serveur(page, ids["cible"])["slides"] == avant["slides"]
    for _ in range(3):
        annuler(page, "Control+y")
    enregistrer(page)
    page.reload()
    page.wait_for_selector(".dm-workspace-thumb")
    assert serveur(page, ids["cible"])["slides"] == fin["slides"] and ordre(page) == ["sld-3", "sld-5"]
