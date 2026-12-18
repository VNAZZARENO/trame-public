"""TASK 27 (phase 4) — ruban Slides simplifié : Dupliquer et Supprimer la slide retirés d'Accueil et d'Insertion, où ils
doublaient le menu des miniatures. Fonctions, raccourcis (Ctrl+D, Suppr dans le volet), confirmation et historique
conservés ; Nouvelle slide, Réutiliser, Renommer et Arrière-plan restent dans Insertion. Vrai serveur Trame, Edge.
"""
from banc_phase4 import projet_serveur, puts, trame, ws  # noqa: F401
from test_personnalisation import annuler
from test_tableaux_dimensions_bordures import enregistrer
from test_tableaux_excel import onglet
from test_task24_menu_miniatures import commande, confirmer, mini
from test_slides_lot_a import sans_identites

RUBAN = ".dm-workspace-ribbon"


def libelles(page):
    return page.locator(f"{RUBAN} button").evaluate_all("bs => bs.filter(b => b.offsetParent).map(b => b.getAttribute('aria-label') || b.textContent.trim())")


def ecarts(a, b, chemin=""):
    """Chemins où deux JSON diffèrent (message d'échec lisible)."""
    if isinstance(a, dict) and isinstance(b, dict):
        return [x for k in sorted(set(a) | set(b)) for x in ecarts(a.get(k), b.get(k), chemin + "." + str(k))]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [x for i, (u, v) in enumerate(zip(a, b)) for x in ecarts(u, v, chemin + "[" + str(i) + "]")]
    return [] if a == b else [(chemin, a, b)]


def slides(page, pid):
    return [s["slideId"] for s in projet_serveur(page, pid)["slides"]]


def test_onglets_accueil_et_insertion(ws):
    page, _ = ws()
    onglet(page, "Accueil")
    accueil = libelles(page)
    assert "Dupliquer la slide" not in accueil and "Supprimer la slide" not in accueil
    assert page.locator(f"{RUBAN} [role=group][aria-label='Diapositives']").count() == 0, "aucun groupe vide"
    assert "Dupliquer" in accueil and "Supprimer" in accueil, "Dupliquer et Supprimer d'un OBJET restent"
    onglet(page, "Insertion")
    insertion = libelles(page)
    assert "Dupliquer la slide" not in insertion and "Supprimer la slide" not in insertion
    for garde in ("Nouvelle slide", "Réutiliser des slides", "Renommer la slide", "Arrière-plan de la slide", "Nouvelle slide avec disposition"):
        assert garde in insertion, garde


def test_fonctions_raccourcis_confirmation_et_historique(ws):
    page, pid = ws()
    depart = projet_serveur(page, pid)
    commande(page, 0, "Dupliquer la slide")                          # 1. menu des miniatures
    assert page.locator("[data-ref=thumbList] .dm-workspace-thumb").count() == 2
    mini(page, 1).click()
    page.keyboard.press("Control+d")                                 # 2. Ctrl+D dans le volet
    assert page.locator("[data-ref=thumbList] .dm-workspace-thumb").count() == 3
    enregistrer(page)
    trois = projet_serveur(page, pid)
    assert len(trois["slides"]) == 3
    def sans_nom(slide):   # banc : le nom d'un objet y vaut son identifiant, remplacé dans l'original seulement
        s = {k: v for k, v in sans_identites(slide).items() if k != "name"}
        s["elements"] = [{k: v for k, v in e.items() if k != "name"} for e in s["elements"]]
        return s
    for s in trois["slides"]:
        assert ecarts(sans_nom(s), sans_nom(depart["slides"][0])) == [], "copies identiques (nouvelles identités), liaisons comprises"
    commande(page, 2, "Supprimer la slide")                          # 3. menu : confirmation demandée
    confirmer(page)
    mini(page, 1).click()
    page.keyboard.press("Delete")                                    # 4. Suppr dans le volet : confirmation aussi
    confirmer(page)
    enregistrer(page)
    assert slides(page, pid) == [depart["slides"][0]["slideId"]]
    for _ in range(4):                                               # quatre pas d'historique
        annuler(page)
    enregistrer(page)
    assert slides(page, pid) == [depart["slides"][0]["slideId"]] and projet_serveur(page, pid)["slides"] == depart["slides"]
    for _ in range(2):
        annuler(page, "Control+y")
    enregistrer(page)
    assert projet_serveur(page, pid)["slides"] == trois["slides"], "rétablir : les deux copies, mêmes identités"
    page.reload()
    page.wait_for_selector("[data-ref=thumbList] .dm-workspace-thumb")
    assert page.locator("[data-ref=thumbList] .dm-workspace-thumb").count() == 3
    assert projet_serveur(page, pid)["slides"] == trois["slides"]
    assert puts(page) and all(st == 200 for _, _, st in puts(page))
