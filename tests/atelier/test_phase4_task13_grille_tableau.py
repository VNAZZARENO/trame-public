"""TASK 13 (phase 4, lot 2) — Insertion › Tableau : grille rapide 7 × 7 et dialogue des grandes tailles (P06).

Un clic (ou Entrée) sur la grille insère UN tableau de la taille montrée (en-tête en plus) ; Échap n'insère rien ; le
dialogue refuse en clair les valeurs hors bornes du moteur (20 colonnes, 50 lignes) et n'insère rien sur Annuler.
Test unique de non-régression ; les gestes ont aussi été faits à la main sur un vrai serveur.
"""
from banc_phase4 import projet_serveur, scene_lot_b, trame, ws  # noqa: F401
from test_tableaux_dimensions_bordures import enregistrer
from test_tableaux_excel import onglet


def tailles(page, pid):
    enregistrer(page)
    return [(len(e["content"]["columns"]), len(e["content"]["rows"])) for e in projet_serveur(page, pid)["slides"][0]["elements"] if e["kind"] == "table"]


def test_grille_7x7_echap_et_dialogue(ws):
    page, pid = scene_lot_b(ws)
    depart = tailles(page, pid)
    onglet(page, "Insertion")
    tableau = page.locator(".dm-workspace-ribbon").get_by_role("button", name="Tableau", exact=True)
    tableau.click()
    page.locator(".dm-tablegrid__cell[data-c='4'][data-r='2']").hover()
    assert page.locator(".dm-tablegrid__label").inner_text() == "4 colonnes × 2 lignes"
    page.locator(".dm-tablegrid__cell[data-c='4'][data-r='2']").click()
    tableau.click()
    for touche in ["ArrowRight"] * 6 + ["ArrowDown"] * 6 + ["Enter"]:                 # 7 × 7 au clavier
        page.keyboard.press(touche)
    tableau.click()
    page.keyboard.press("Escape")
    assert tailles(page, pid) == depart + [(4, 2), (7, 7)], "un tableau par geste ; Échap n'insère rien"
    tableau.click()
    page.get_by_role("menuitem", name="Insérer un tableau…", exact=True).click()
    d = page.locator(".dm-workspace-overlay [role=dialog][aria-label='Insérer un tableau']")
    d.get_by_label("Nombre de colonnes", exact=True).fill("21")
    d.get_by_role("button", name="Insérer", exact=True).click()
    assert "de 1 à 20 colonnes" in d.locator("[role=alert]").inner_text()
    d.get_by_role("button", name="Annuler", exact=True).click()
    assert tailles(page, pid) == depart + [(4, 2), (7, 7)], "refus et Annuler : rien d'inséré"
