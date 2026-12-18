"""T05.16 — Rechercher, naviguer entre les résultats, remplacer, remplacer les polices (vraie application, Edge).

Projet synthétique : zone de texte dont le texte est réparti sur plusieurs passages stylés, tableau dont une cellule
de TEXTE est reliée à une série fictive du faux DataLoader (protégée), graphiques du banc TASK 07.
"""
import copy

import pytest

from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import annuler, noeud
from test_task07_avance import LIEE, elements_de_test, serveur
from test_tableaux_dimensions_bordures import enregistrer   # attend l'état « enregistré » ; aucune reprise sur erreur

CREER = """async elements => {
  const U = DeckMaker.utils;
  const cree = await (await fetch('api/projets', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({nom: 'Test recherche', auteur: 'Test'})})).json();
  const p = await (await fetch('api/projets/' + cree.projectId)).json();
  const t = Object.assign(U.createElement('text'), {elementId: 'el-txt', name: 'Texte', layout: {x: 0.45, y: 0.45, width: 0.5, height: 0.12, rotation: 0}});
  t.content.paragraphs[0].runs = [{text: 'Rapport ZZ ', style: {bold: true, fontFamily: 'Calibri'}}, {text: 'Act', style: {italic: true}},
                                  {text: 'ions du mois', style: {color: '#96174B'}}];
  t.content.text = 'Rapport ZZ Actions du mois';
  p.slides[0].elements = elements.concat([t]);
  const r = await fetch('api/projets/' + p.projectId, {method: 'PUT', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
  if (!r.ok) throw new Error(r.status + ' ' + await r.text());
  return p.projectId;
}"""


def elements():
    tab, courbe = copy.deepcopy(elements_de_test()[0]), copy.deepcopy(elements_de_test()[4])
    for b in tab["bindings"]:
        if b["bindingId"] == "b-r2-c1":
            b.update(LIEE)                                               # « ZZ Crédit » : texte relié, jamais remplacé
    tab["style"]["fontFamily"] = "Calibri"
    courbe["layout"].update(x=0.5, y=0.65, width=0.45, height=0.3)
    return [tab, courbe]


@pytest.fixture
def atelier(navigateur, trame):  # noqa: F811
    contexte = navigateur.new_context(viewport={"width": 1600, "height": 950})
    contexte.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = contexte.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{trame}/donnees")
    page.wait_for_function("window.DeckMaker && DeckMaker.utils")
    pid = page.evaluate(CREER, elements())
    page.goto(f"{trame}/projets/{pid}")
    page.wait_for_selector("[data-dm-element-id='el-txt']")
    yield page, pid
    contexte.close()
    assert not erreurs, f"Erreurs JavaScript : {erreurs}"


def volet(page, texte, remplacement=None):
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Remplacer", exact=True).click()
    pane = page.get_by_role("complementary", name="Rechercher et remplacer")
    pane.get_by_label("Rechercher dans les slides", exact=True).fill(texte)
    if remplacement is not None:
        pane.get_by_label("Remplacer par", exact=True).fill(remplacement)
    return pane


def compteur(pane):
    return pane.locator(".dm-workspace-lot2-counter").inner_text()


def selection(page):
    return page.evaluate("() => [...document.querySelectorAll('.dm-workspace-slide .dm-workspace-el--selected')].map(n => n.dataset.dmElementId)")


def els(page, pid):
    return {e["elementId"]: e for e in serveur(page, pid)["slides"][0]["elements"]}


def test_precedent_suivant_entree_compteur_et_bouclage(atelier):
    page, pid = atelier
    pane = volet(page, "ZZ")
    # « ZZ » : cellules « ZZ Actions » et « ZZ Crédit » (reliée), puis la zone de texte
    n = int(pane.locator("[role=status]").inner_text().split(" ")[0])
    assert n == 3 and compteur(pane) == "– / 3"
    champ = pane.get_by_label("Rechercher dans les slides", exact=True)
    champ.press("Enter")                                                 # premier résultat
    assert compteur(pane) == "1 / 3" and selection(page) == ["el-tab"]
    assert pane.locator(".dm-workspace-lot2-results button[aria-pressed=true]").count() == 1
    pane.get_by_role("button", name="Résultat suivant").click()
    assert compteur(pane) == "2 / 3"
    pane.get_by_role("button", name="Résultat suivant").click()
    assert compteur(pane) == "3 / 3" and selection(page) == ["el-txt"]
    pane.get_by_role("button", name="Résultat suivant").click()          # bouclage
    assert compteur(pane) == "1 / 3"
    champ.press("Shift+Enter")                                           # précédent, bouclage arrière
    assert compteur(pane) == "3 / 3"
    pane.locator(".dm-workspace-lot2-results button").nth(1).click()     # clic dans la liste
    assert compteur(pane) == "2 / 3" and "liaison protégée" in pane.locator(".dm-workspace-lot2-results button").nth(1).inner_text()
    champ.fill("introuvable")
    assert compteur(pane) == "Aucun résultat"


def test_remplacer_ce_resultat_passe_au_suivant_et_protege_la_cellule_reliee(atelier):
    page, pid = atelier
    avant = els(page, pid)
    pane = volet(page, "ZZ", "YY")
    pane.locator(".dm-workspace-lot2-results button").nth(1).click()     # « ZZ Crédit » : cellule reliée
    pane.get_by_role("button", name="Remplacer ce résultat", exact=True).click()
    assert "0 remplacement(s) ; 1 résultat(s) protégé(s)" in page.locator(".dm-workspace-toast").last.inner_text()
    assert compteur(pane) == "3 / 3"                                     # protégé : on passe au suivant
    pane.get_by_role("button", name="Remplacer ce résultat", exact=True).click()   # le texte
    assert compteur(pane) == "2 / 2"                                     # remplacé : il ne compte plus
    enregistrer(page)
    e = els(page, pid)
    assert e["el-txt"]["content"]["text"] == "Rapport YY Actions du mois"
    assert e["el-txt"]["content"]["paragraphs"][0]["runs"][0] == {"text": "Rapport YY ", "style": {"bold": True, "fontFamily": "Calibri"}}
    assert e["el-tab"] == avant["el-tab"]                                # cellule reliée et autres cellules intactes
    annuler(page)                                                        # un seul pas
    enregistrer(page)
    assert els(page, pid)["el-txt"]["content"] == avant["el-txt"]["content"]


def test_remplacer_tout_texte_fractionne_cellule_libre_reliee_protegee_et_rechargement(atelier):
    page, pid = atelier
    avant = els(page, pid)
    pane = volet(page, "Z Actions du", "Z Ventes du")                    # couvre trois passages stylés
    pane.get_by_role("button", name="Remplacer tout", exact=True).click()
    enregistrer(page)
    runs = els(page, pid)["el-txt"]["content"]["paragraphs"][0]["runs"]
    assert "".join(r["text"] for r in runs) == "Rapport ZZ Ventes du mois"
    assert runs[0]["style"] == {"bold": True, "fontFamily": "Calibri"}                      # styles voisins conservés
    assert runs[-1] == {"text": " mois", "style": {"color": "#96174B"}}
    pane.get_by_label("Rechercher dans les slides", exact=True).fill("ZZ")
    pane.get_by_label("Remplacer par", exact=True).fill("XX")
    pane.get_by_role("button", name="Remplacer tout", exact=True).click()
    assert "2 remplacement(s) ; 1 résultat(s) protégé(s)" in page.locator(".dm-workspace-toast").last.inner_text()
    enregistrer(page)
    e = els(page, pid)
    rows = e["el-tab"]["content"]["rows"]
    assert rows[0]["cells"]["c1"]["value"] == "XX Actions" and rows[1]["cells"]["c1"]["value"] == "ZZ Crédit"
    assert e["el-tab"]["bindings"] == avant["el-tab"]["bindings"] and rows[0]["cells"]["c2"] == avant["el-tab"]["content"]["rows"][0]["cells"]["c2"]
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-txt']")
    assert "XX Actions" in noeud(page, "el-tab").inner_text() and "ZZ Crédit" in noeud(page, "el-tab").inner_text()


def test_remplacer_une_police_partout_en_un_pas_sans_toucher_aux_valeurs(atelier):
    page, pid = atelier
    avant = els(page, pid)
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Remplacer les polices").click()
    menu = page.locator(".dm-workspace-menu:not(.dm-anim-sortie)")
    menu.get_by_role("menuitem").filter(has_text="Calibri").first.click()
    page.locator(".dm-workspace-menu:not(.dm-anim-sortie)").get_by_role("menuitem", name="Remplacer « Calibri » par « Arial »", exact=True).click()
    enregistrer(page)
    e = els(page, pid)
    assert e["el-tab"]["style"]["fontFamily"] == "Arial" and e["el-courbe"]["style"]["fontFamily"] == "Arial"
    assert e["el-txt"]["content"]["paragraphs"][0]["runs"][0]["style"]["fontFamily"] == "Arial"
    assert e["el-tab"]["content"] == avant["el-tab"]["content"] and e["el-tab"]["bindings"] == avant["el-tab"]["bindings"]
    assert e["el-txt"]["content"]["text"] == avant["el-txt"]["content"]["text"]
    annuler(page)                                                        # un seul pas pour toute la présentation
    enregistrer(page)
    assert els(page, pid) == avant
