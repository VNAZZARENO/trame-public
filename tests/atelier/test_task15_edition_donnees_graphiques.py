"""Phase 3, TASK 15 — réception de l'édition des données des graphiques (TM-068), vraie application Trame (Edge).

Banc TASK 07 / T05.27 (projet synthétique, faux DataLoader, séries fictives « ZZ… XX ») :
1. Graphique libre : valeur, catégorie et nouvelle série en un seul « Appliquer » ; Annuler / Rétablir ; rechargement.
2. Graphique relié : saisie, Suppr, catégories, lignes, collage d'un bloc Excel et suppression de la série reliée sont
   refusés avec explication ; seule la série libre voisine reçoit le collage ; liaison, identifiants et points reliés
   strictement inchangés.
"""
from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import annuler, enregistrer, noeud
from test_task07_avance import atelier, el_serveur, relier  # noqa: F401
from test_series_graphiques import FEUILLE, appliquer, case, dernier_toast, legende, menu_item, protegees, ruban_graphique, statut

COLLER = """([texte]) => { const dt = new DataTransfer(); dt.setData('text/plain', texte);
  document.querySelector('.dm-workspace-dialog--sheet .dm-workspace-sheet__sel').dispatchEvent(
    new ClipboardEvent('paste', {clipboardData: dt, bubbles: true, cancelable: true})); }"""


def feuille(page, eid):
    ruban_graphique(page, eid, "Accueil").get_by_role("button", name="Modifier les données").click()
    page.locator(FEUILLE).wait_for()


def saisir(page, r, c, texte):
    case(page, r, c).dblclick()
    entree = page.locator(f"{FEUILLE} .dm-workspace-sheet__input")
    entree.fill(texte)
    entree.press("Enter")


def test_graphique_libre_valeur_categorie_serie_annuler_retablir_recharger(atelier):
    page, pid = atelier
    avant = el_serveur(page, pid, "el-courbe")
    feuille(page, "el-courbe")
    saisir(page, 0, 0, "12,5")                                           # valeur
    saisir(page, 1, -1, "15/05/2026")                                    # catégorie (axe de dates)
    page.locator(FEUILLE).get_by_role("button", name="Ajouter une série").click()
    entree = page.locator(f"{FEUILLE} .dm-workspace-sheet__input")      # nom de la nouvelle colonne
    entree.fill("Objectif")
    entree.press("Enter")
    page.keyboard.type("8")
    page.keyboard.press("Enter")
    appliquer(page)
    assert legende(page, "el-courbe") == ["Courbe", "Objectif"]
    annuler(page)                                                        # un seul pas : tout revient
    assert legende(page, "el-courbe") == ["Courbe"]
    enregistrer(page)
    assert el_serveur(page, pid, "el-courbe") == avant
    annuler(page, "Control+y")
    enregistrer(page)
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-courbe'] svg")
    assert legende(page, "el-courbe") == ["Courbe", "Objectif"]
    e = el_serveur(page, pid, "el-courbe")
    s1, s2 = e["content"]["series"]
    assert s1["cachedPoints"][0] == {"x": "2026-04-30", "y": 12.5} and s1["cachedPoints"][1]["x"] == "2026-05-15"
    assert [p["y"] for p in s1["cachedPoints"][1:]] == [p["y"] for p in avant["content"]["series"][0]["cachedPoints"][1:]]
    assert (s2["label"], s2["cachedPoints"]) == ("Objectif", [{"x": "2026-04-30", "y": 8}])
    assert e["elementId"] == avant["elementId"] and s1["seriesKey"] == "s1" and s1["bindingId"] == "b-c1"
    assert [b["bindingId"] for b in e["bindings"]] == ["b-c1", s2["bindingId"]] and not any(b["seriesId"] for b in e["bindings"])


def test_graphique_relie_modification_et_suppression_refusees_sans_rien_toucher(atelier):
    page, pid = atelier
    relier(page, "el-combi", 0, "ZZTX10 XX")                             # s1 « Encours » reliée, s2 « Taux » libre
    enregistrer(page)
    avant = el_serveur(page, pid, "el-combi")
    garde = protegees(avant)
    assert garde[0] and garde[1]
    feuille(page, "el-combi")
    assert "DataLoader" in page.locator(f"{FEUILLE} .dm-workspace-sheet__hint--warning").inner_text()
    case(page, 0, 0).dblclick()                                          # valeur reliée : pas de saisie
    assert page.locator(f"{FEUILLE} .dm-workspace-sheet__input").count() == 0 and "DataLoader" in statut(page)
    case(page, 2, 0).click()
    page.keyboard.press("Delete")                                        # effacement refusé
    assert "DataLoader" in statut(page)
    case(page, 1, -1).dblclick()                                         # catégories figées par la série reliée
    assert page.locator(f"{FEUILLE} .dm-workspace-sheet__input").count() == 0 and "Catégories fixées" in statut(page)
    for nom in ("Ajouter une ligne", "Supprimer la ligne"):
        assert page.locator(FEUILLE).get_by_role("button", name=nom).is_disabled()
    case(page, -1, 0).click()
    page.locator(FEUILLE).get_by_role("button", name="Supprimer la série").click()
    assert "reliée au DataLoader" in statut(page)
    case(page, 0, 0).click()
    page.evaluate(COLLER, ["99\t7,5"])                                  # bloc Excel sur la colonne reliée puis la libre
    assert "1 case(s) collée(s)" in statut(page) and "1 protégée(s)" in statut(page)
    appliquer(page)
    ruban_graphique(page, "el-combi").get_by_role("button", name="Supprimer une série").click()
    menu_item(page, "Encours — reliée (protégée)").click()               # ruban : même refus, expliqué
    assert "reliée au DataLoader" in dernier_toast(page)
    enregistrer(page)
    e = el_serveur(page, pid, "el-combi")
    assert protegees(e) == garde, "liaison et points reliés strictement inchangés"
    assert e["bindings"] == avant["bindings"] and e["elementId"] == avant["elementId"]
    assert [(s["seriesKey"], s["bindingId"]) for s in e["content"]["series"]] == [(s["seriesKey"], s["bindingId"]) for s in avant["content"]["series"]]
    assert e["content"]["series"][1]["cachedPoints"][0]["y"] == 7.5      # seule la série libre a reçu le collage
    annuler(page)
    enregistrer(page)
    assert el_serveur(page, pid, "el-combi") == avant                     # retour exact
    annuler(page, "Control+y")
    enregistrer(page)
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-combi'] svg")
    assert el_serveur(page, pid, "el-combi") == e and legende(page, "el-combi") == ["Encours", "Taux"]
