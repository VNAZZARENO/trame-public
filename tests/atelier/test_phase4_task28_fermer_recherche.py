"""TASK 28 (phase 4) — « Fermer la recherche » clairement visible en bas à droite du panneau, focus rendu à la fermeture.

Avant : bouton ordinaire en HAUT du panneau, qui défilait hors de vue avec une longue liste de résultats ; à la
fermeture, le focus n'allait qu'à un objet sélectionné (sinon perdu). Après : pied collant en bas à droite, toujours
visible (0, 1, 100 résultats, petit écran, liste défilée) ; Échap ferme aussi ; le focus revient d'où l'on venait
(bouton du ruban, objet de la slide). Compteurs, navigation, résultats et Remplacer inchangés. Vrai serveur, Edge.
"""
import pytest

from banc_phase4 import projet_serveur, puts, trame, ws  # noqa: F401
from test_personnalisation import annuler, noeud
from test_tableaux_dimensions_bordures import enregistrer
from test_tableaux_excel import onglet

PANNEAU = "aside.dm-workspace-lot2-panel[aria-label='Rechercher et remplacer']"
TEXTES = """[['tx-cent', Array.from({length: 100}, (_, i) => 'zq' + i).join(' '), 0.05], ['tx-un', 'alpha unique', 0.5]].map(([id, t, x]) =>
  Object.assign(U.createElement('text'), {elementId: id, name: id, layout: {x, y: 0.75, width: 0.4, height: 0.2, rotation: 0},
    content: {text: t, paragraphs: U.text.fromPlainText(t)}}))"""


def fermer(page):
    return page.locator(PANNEAU).get_by_role("button", name="Fermer la recherche", exact=True)


def chercher(page, texte):
    page.get_by_label("Rechercher dans les slides", exact=True).fill(texte)


def en_bas_a_droite_et_visible(page):
    p, b = page.locator(PANNEAU).bounding_box(), fermer(page).bounding_box()
    vue = page.viewport_size
    assert b["y"] + b["height"] <= p["y"] + p["height"] + 0.5 and b["y"] + b["height"] >= p["y"] + p["height"] - 24, (p, b)
    assert abs((b["x"] + b["width"]) - (p["x"] + p["width"] - 16)) <= 3, "aligné à droite"
    assert b["y"] >= 0 and b["y"] + b["height"] <= vue["height"], "dans la fenêtre"
    assert page.evaluate("([x, y]) => !!document.elementFromPoint(x, y).closest('.dm-workspace-lot2-close')", [b["x"] + b["width"] / 2, b["y"] + b["height"] / 2]), "non recouvert"


@pytest.mark.parametrize("vue", [(1600, 950), (1024, 600)], ids=["grand", "petit-ecran"])
def test_bouton_visible_0_1_100_resultats_et_defilement(ws, vue):
    page, pid = ws(largeur=vue[0], hauteur=vue[1], ajouts=TEXTES)
    depart = projet_serveur(page, pid)
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+f")
    for texte, compteur in (("introuvable", "Aucun résultat"), ("alpha", "– / 1"), ("zq", "– / 100")):
        chercher(page, texte)
        assert page.locator(f"{PANNEAU} .dm-workspace-lot2-counter").inner_text() == compteur
        en_bas_a_droite_et_visible(page)
    assert page.locator(f"{PANNEAU} .dm-workspace-lot2-results button").count() == 100
    defile = page.locator(PANNEAU).evaluate("p => p.scrollHeight > p.clientHeight")
    assert defile, "100 résultats : le panneau défile"
    for pos in ("p => p.scrollTop = p.scrollHeight", "p => p.scrollTop = 0"):
        page.locator(PANNEAU).evaluate(pos)
        en_bas_a_droite_et_visible(page)
    page.get_by_label("Rechercher dans les slides", exact=True).press("Enter")       # navigation et compteur inchangés
    page.get_by_role("button", name="Résultat suivant", exact=True).click()
    assert page.locator(f"{PANNEAU} .dm-workspace-lot2-counter").inner_text() == "2 / 100"
    page.get_by_role("button", name="Résultat précédent", exact=True).click()
    assert page.locator(f"{PANNEAU} .dm-workspace-lot2-counter").inner_text() == "1 / 100"
    fermer(page).click()
    assert page.locator(PANNEAU).count() == 0
    page.reload()
    page.wait_for_selector("[data-dm-element-id='tx-cent']")
    assert projet_serveur(page, pid) == depart, "rechercher et naviguer ne modifient rien"


def test_focus_rendu_echap_remplacer_et_historique(ws):
    page, pid = ws(ajouts=TEXTES)
    onglet(page, "Accueil")
    rechercher = page.locator(".dm-workspace-ribbon").get_by_role("button", name="Rechercher", exact=True)
    rechercher.click()                                                          # 1. ouvert par le ruban
    assert page.evaluate("() => document.activeElement.getAttribute('aria-label')") == "Rechercher dans les slides"
    fermer(page).click()
    assert page.evaluate("() => document.activeElement.getAttribute('aria-label')") == "Rechercher", "focus rendu au bouton du ruban"
    noeud(page, "tx-un").click()                                                # 2. Ctrl+F depuis un objet, Échap
    page.keyboard.press("Control+f")
    chercher(page, "alpha")
    page.keyboard.press("Escape")
    assert page.locator(PANNEAU).count() == 0
    assert page.evaluate("() => document.activeElement.getAttribute('data-dm-element-id')") == "tx-un", "focus rendu à l'objet"
    page.keyboard.press("Control+h")                                            # 3. Remplacer, puis Ctrl+Z
    chercher(page, "alpha")
    page.get_by_label("Remplacer par", exact=True).fill("beta")
    page.get_by_role("button", name="Remplacer ce résultat", exact=True).click()
    assert page.locator(f"{PANNEAU} .dm-workspace-lot2-counter").inner_text() == "Aucun résultat"
    fermer(page).click()
    enregistrer(page)
    texte = lambda: next(e for e in projet_serveur(page, pid)["slides"][0]["elements"] if e["elementId"] == "tx-un")["content"]["text"]
    assert texte() == "beta unique"
    annuler(page)
    enregistrer(page)
    assert texte() == "alpha unique"
    annuler(page, "Control+y")
    enregistrer(page)
    page.reload()
    page.wait_for_selector("[data-dm-element-id='tx-un']")
    assert texte() == "beta unique"
    assert puts(page) and all(st == 200 for _, _, st in puts(page))
