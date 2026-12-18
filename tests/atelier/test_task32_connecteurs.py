"""TASK 32 (P09d, T05.22) — connecteurs droits, en angle et courbes : toujours attachés aux bons objets.

Même banc que T05.22 (test_formes_rotation_styles.atelier : serveur Trame de test, données temporaires, faux
DataLoader). Les trois tracés relient « sh-rect » à « sh-ell ». On lit le rendu (bouts du tracé sur les sites
d'ancrage), le JSON enregistré, l'annulation et le rechargement.
"""
from test_formes_rotation_styles import atelier, choisir, els, enregistrer  # noqa: F401
from test_formes_styles_avances import format_forme
from test_formes_t05_22 import RELIES, RUBAN, bouts_sur_les_sites, centre, glisser, relier
from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import annuler, noeud
from test_task07_avance import serveur
from test_task24_menu_miniatures import commande

TRACES = (("Connecteur droit", "straight"), ("Connecteur en angle avec flèche", "elbow"), ("Connecteur courbe avec flèche", "curved"))


def trois_connecteurs(page, pid):
    ids = {}
    for libelle, route in TRACES:
        cid = relier(page, pid, "sh-rect", "sh-ell", libelle)
        assert els(page, pid)[cid]["content"]["connector"]["route"] == route
        ids[route] = cid
    return ids


def attaches(k):
    return k["start"]["elementId"], k["end"]["elementId"]


# 1. Les trois tracés suivent déplacement, redimensionnement et rotation ; ancrages conservés ---------------------
def test_trois_traces_suivent_deplacement_taille_rotation(atelier):
    page, pid = atelier
    avant = els(page, pid)
    ids = trois_connecteurs(page, pid)
    x, y = centre(page, "sh-ell")
    glisser(page, (x, y), (x + 70, y + 90))                                   # déplacement de la cible
    choisir(page, "sh-rect")
    h = noeud(page, "sh-rect").locator(".dm-workspace-handle[data-dir='e']").bounding_box()
    glisser(page, (h["x"] + 4, h["y"] + 4), (h["x"] + 50, h["y"] + 4))         # redimensionnement de la source
    choisir(page, "sh-rect")
    format_forme(page)
    champ = page.locator(f"{RUBAN} input[aria-label='Rotation (°)']")
    champ.fill("45")                                                           # rotation de la source
    champ.press("Enter")
    enregistrer(page)
    e = els(page, pid)
    assert e["sh-rect"]["layout"]["rotation"] == 45 and e["sh-ell"]["layout"]["y"] > avant["sh-ell"]["layout"]["y"]
    for route, cid in ids.items():
        k = bouts_sur_les_sites(page, pid, cid)                                # bouts du tracé sur les sites enregistrés
        assert attaches(k) == ("sh-rect", "sh-ell") and k["route"] == route
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{ids['curved']}']")
    for cid in ids.values():
        assert attaches(bouts_sur_les_sites(page, pid, cid)) == ("sh-rect", "sh-ell")
    for eid in RELIES:
        assert els(page, pid)[eid] == avant[eid]


# 2. Slide dupliquée : connecteurs vers les COPIES ; cible supprimée sur la copie ; annuler / rétablir ; recharger --
def test_slide_dupliquee_references_vers_les_copies_et_suppression_d_une_cible(atelier):
    page, pid = atelier
    ids = trois_connecteurs(page, pid)
    page.keyboard.press("Escape")
    commande(page, 0, "Dupliquer la slide")   # TASK 27 : menu des miniatures (bouton du ruban retiré)
    enregistrer(page)
    p = serveur(page, pid)
    s1 = {x["elementId"]: x for x in p["slides"][0]["elements"]}
    s2 = {x["elementId"]: x for x in p["slides"][1]["elements"]}
    assert not set(s1) & set(s2)                                               # aucun identifiant partagé
    rect2 = next(i for i, x in s2.items() if x["name"] == "sh-rect")
    ell2 = next(i for i, x in s2.items() if x["name"] == "sh-ell")
    copies = {x["content"]["connector"]["route"]: i for i, x in s2.items() if x["content"].get("connector")}
    assert set(copies) == {"straight", "elbow", "curved"}
    for route, cid in copies.items():
        assert attaches(s2[cid]["content"]["connector"]) == (rect2, ell2)      # vers les copies, jamais vers la slide 1
        assert attaches(s1[ids[route]]["content"]["connector"]) == ("sh-rect", "sh-ell")
    # suppression de la cible copiée (slide 2) : ses connecteurs se détachent, la slide 1 ne bouge pas
    page.locator(".dm-workspace-thumbs__list .dm-workspace-thumb").nth(1).click()
    page.keyboard.press("Escape")
    noeud(page, ell2).click()
    page.keyboard.press("Delete")
    enregistrer(page)
    p = serveur(page, pid)
    s2b = {x["elementId"]: x for x in p["slides"][1]["elements"]}
    assert ell2 not in s2b and all(attaches(s2b[c]["content"]["connector"]) == (rect2, None) for c in copies.values())
    assert p["slides"][0]["elements"] == list(s1.values())                     # slide d'origine strictement intacte
    assert page.evaluate("p => DeckMaker.utils.validateProject(p)", p) == {"ok": True, "errors": []}   # aucune orpheline
    annuler(page)                                                              # un pas : cible et attaches revenues
    enregistrer(page)
    s2c = {x["elementId"]: x for x in serveur(page, pid)["slides"][1]["elements"]}
    assert all(attaches(s2c[c]["content"]["connector"]) == (rect2, ell2) for c in copies.values())
    annuler(page, "Control+y")
    enregistrer(page)
    page.reload()
    page.wait_for_selector(".dm-workspace-thumb")
    p = serveur(page, pid)
    s2d = {x["elementId"]: x for x in p["slides"][1]["elements"]}
    assert ell2 not in s2d and all(attaches(s2d[c]["content"]["connector"]) == (rect2, None) for c in copies.values())
    assert p["slides"][0]["elements"] == list(s1.values())
