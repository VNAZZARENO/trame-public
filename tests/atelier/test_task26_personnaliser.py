"""TASK 26 (AV01, P10, P22) — l'ancien panneau Personnaliser est réservé aux graphiques.

Texte, tableau, forme, image : aucun point d'entrée vers Personnaliser (bouton de l'Accueil, menu contextuel, ruban
contextuel, double-clic, Entrée, onglets) ; leurs réglages restent dans les rubans, nom et description dans Données.
Graphiques libres et reliés : Personnaliser, Données et liaisons inchangés. Vraie application Trame (Edge), projet de test
créé par l'API, faux DataLoader (séries fictives).
"""
import pytest

from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import PNG, annuler, enregistrer, noeud
from test_task07_avance import relier

CREER = """async png => {
  const U = DeckMaker.utils;
  const cree = await (await fetch('api/projets', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({nom: 'Test TASK 26', auteur: 'Test'})})).json();
  const p = await (await fetch('api/projets/' + cree.projectId)).json();
  const tb = U.createElement('table'); tb.layout = {x: 0.02, y: 0.05, width: 0.4, height: 0.25, rotation: 0};
  const tx = U.createElement('text'); tx.layout = {x: 0.45, y: 0.05, width: 0.2, height: 0.1, rotation: 0};
  const rect = U.createElement('shape'); rect.layout = {x: 0.7, y: 0.05, width: 0.12, height: 0.15, rotation: 0};
  const img = U.createElement('image'); img.content.src = png; img.layout = {x: 0.85, y: 0.05, width: 0.12, height: 0.15, rotation: 0};
  const libre = U.createElement('chart'); libre.layout = {x: 0.02, y: 0.4, width: 0.45, height: 0.5, rotation: 0};
  const lie = U.createElement('chart'); lie.layout = {x: 0.52, y: 0.4, width: 0.45, height: 0.5, rotation: 0};
  p.slides[0].elements.push(tb, tx, rect, img, libre, lie);
  const r = await fetch('api/projets/' + p.projectId, {method: 'PUT', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
  if (!r.ok) throw new Error(await r.text());
  return {projet: p.projectId, tableau: tb.elementId, texte: tx.elementId, forme: rect.elementId, image: img.elementId,
          libre: libre.elementId, lie: lie.elementId};
}"""


@pytest.fixture
def atelier(navigateur, trame):  # noqa: F811
    contexte = navigateur.new_context(viewport={"width": 1600, "height": 950})
    contexte.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = contexte.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{trame}/donnees")
    page.wait_for_function("window.DeckMaker && DeckMaker.utils")
    ids = page.evaluate(CREER, PNG)
    page.goto(f"{trame}/projets/{ids['projet']}")
    page.wait_for_selector(f"[data-dm-element-id='{ids['lie']}']")
    yield page, ids
    contexte.close()
    assert not erreurs, f"Erreurs JavaScript : {erreurs}"


RUBAN = ".dm-workspace-ribbon"
NON_GRAPHIQUES = ["texte", "tableau", "forme", "image"]
FORMAT = {"texte": "Format de la zone", "forme": "Format de la forme", "image": "Format de l'image"}


def selectionner(page, ids, cle):
    if cle == "tableau":
        noeud(page, ids[cle]).locator("td").first.click()
        noeud(page, ids[cle]).locator("td").first.click(modifiers=["Alt"])   # tableau entier (geste de TASK 12)
    else:
        noeud(page, ids[cle]).click()


def onglet(page, nom):
    page.locator(RUBAN).get_by_role("tab", name=nom, exact=True).click()


def bouton(page, nom):
    return page.locator(RUBAN).get_by_role("button", name=nom, exact=True)


def menu_contextuel(page, ids, cle):
    noeud(page, ids[cle]).click(button="right")
    menu = page.locator(".dm-workspace-menu:not(.dm-anim-sortie)")
    menu.wait_for()
    textes = menu.get_by_role("menuitem").all_inner_texts()
    page.keyboard.press("Escape")
    return textes


def personnaliser_visible(page):
    return page.locator(".dm-panel-customize").count() > 0 or page.locator("[data-ref=panelTabs]").is_visible()


def ouvrir_personnaliser(page, ids, cle):
    selectionner(page, ids, cle)
    onglet(page, "Accueil")
    bouton(page, "Personnaliser").click()
    page.wait_for_selector(f".dm-panel-customize[data-dm-element-id='{ids[cle]}']")


@pytest.mark.parametrize("cle", NON_GRAPHIQUES)
def test_aucun_acces_a_personnaliser_hors_graphique(atelier, cle):
    page, ids = atelier
    selectionner(page, ids, cle)
    onglet(page, "Accueil")
    assert bouton(page, "Personnaliser").count() == 0                                  # ruban Accueil
    assert bouton(page, "Données").is_enabled()
    assert not any("Personnaliser" in t for t in menu_contextuel(page, ids, cle))     # clic droit
    if cle in FORMAT:                                                                  # ruban contextuel
        selectionner(page, ids, cle)
        onglet(page, FORMAT[cle])
        assert bouton(page, "Plus d'options").count() == 0
        bouton(page, "Nom et description").click()
    else:
        bouton(page, "Données").click()
    page.wait_for_selector(".dm-workspace-panel [data-dm-ident=name]")
    assert not personnaliser_visible(page)                                             # ni onglet ni panneau fantôme
    if cle in ("forme", "image"):                                                      # double-clic : Données
        noeud(page, ids[cle]).dblclick()
        page.wait_for_selector(".dm-workspace-panel [data-dm-ident=name]")
        assert not personnaliser_visible(page)


@pytest.mark.parametrize("cle", ["texte", "forme", "image"])
def test_nom_et_description_deplaces_dans_donnees(atelier, cle):
    """Seul réglage de l'ancien panneau absent des rubans : nom et description, désormais dans Données."""
    page, ids = atelier
    selectionner(page, ids, cle)
    onglet(page, FORMAT[cle])
    bouton(page, "Nom et description").click()
    panneau = page.locator(".dm-workspace-panel")
    nom = panneau.locator("[data-dm-ident=name]")
    nom.fill(f"Nom {cle}")
    nom.press("Tab")
    desc = panneau.locator("[data-dm-ident=description]")
    desc.fill(f"Description {cle} (test)")
    desc.press("Tab")
    enregistrer(page)
    lire = lambda: next(e for d in page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", ids["projet"])["slides"]
                        for e in d["elements"] if e["elementId"] == ids[cle])
    e = lire()
    assert e["name"] == f"Nom {cle}" and e["description"] == f"Description {cle} (test)"
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{ids[cle]}']")
    selectionner(page, ids, cle)
    onglet(page, "Accueil")
    bouton(page, "Données").click()
    assert page.locator(".dm-workspace-panel [data-dm-ident=name]").input_value() == f"Nom {cle}"
    annuler(page)                                                                       # rien à annuler après rechargement
    assert lire()["name"] == f"Nom {cle}"


def test_reglages_deplaces_forme_valeurs_libres_annuler_retablir_rechargement(atelier):
    """Opacité et épaisseur libres (autrefois dans Personnaliser) : « Autre… » du ruban, mêmes opérations et bornes."""
    page, ids = atelier
    forme = lambda: noeud(page, ids["forme"]).locator(".dm-workspace-shape")
    selectionner(page, ids, "forme")
    onglet(page, "Format de la forme")
    liste = lambda nom: page.locator(f"{RUBAN} select[aria-label='{nom}']")

    def autre(nom, valeur):
        liste(nom).select_option("autre")
        page.wait_for_selector("#dm-workspace-dialog-input")
        page.fill("#dm-workspace-dialog-input", valeur)
        page.press("#dm-workspace-dialog-input", "Enter")
        page.wait_for_selector("#dm-workspace-dialog-input", state="detached")

    serveur = lambda: next(e for d in page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", ids["projet"])["slides"]
                           for e in d["elements"] if e["elementId"] == ids["forme"])
    autre("Transparence du remplissage", "35")
    assert "65%" in forme().evaluate("f => f.style.background")
    assert liste("Transparence du remplissage").input_value() == "0.65"                # valeur libre affichée
    autre("Épaisseur du contour", "2,25")
    enregistrer(page)
    st = serveur()["style"]
    assert st["fillOpacity"] == 0.65 and st["strokeWidthPt"] == 2.25
    autre("Épaisseur du contour", "25")                                                 # hors bornes : refus, rien ne change
    assert "jusqu'à 20 pt" in page.locator(".dm-workspace-toast").last.inner_text()
    annuler(page)                                                                       # une entrée par réglage
    enregistrer(page)
    st2 = serveur()["style"]
    assert st2["fillOpacity"] == 0.65 and st2.get("strokeWidthPt") != 2.25           # Ctrl+Z : épaisseur annulée
    annuler(page, "Control+y")
    enregistrer(page)
    assert serveur()["style"]["strokeWidthPt"] == 2.25                                  # Ctrl+Y : rétablie
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{ids['forme']}']")
    assert "65%" in forme().evaluate("f => f.style.background")


def test_graphique_libre_personnaliser_complet(atelier):
    page, ids = atelier
    ouvrir_personnaliser(page, ids, "libre")
    assert page.locator("[data-ref=panelTabs]").is_visible()
    assert any("Personnaliser" in t for t in menu_contextuel(page, ids, "libre"))
    for nom in ("Création de graphique", "Format"):
        onglet(page, nom)
        assert bouton(page, "Plus d'options").count() == 1
    page.locator(".dm-panel-customize [data-dm-section=texts]").click()
    # P10-06 : le titre se modifie directement dans le graphique (double-clic), plus dans la sidebar
    noeud(page, ids["libre"]).locator(".dm-workspace-chart__title").dblclick()
    titre = noeud(page, ids["libre"]).locator(".dm-chart-text-edit")
    titre.fill("Titre TASK 26")
    titre.press("Enter")
    assert noeud(page, ids["libre"]).locator(".dm-workspace-chart__title").text_content() == "Titre TASK 26"
    enregistrer(page)
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{ids['libre']}']")
    assert noeud(page, ids["libre"]).locator(".dm-workspace-chart__title").text_content() == "Titre TASK 26"


def test_graphique_lie_personnaliser_donnees_et_liaisons(atelier):
    page, ids = atelier
    relier(page, ids["lie"], 0, "ZZAP XX")                                              # série fictive du faux DataLoader
    lire = lambda: next(e for d in page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", ids["projet"])["slides"]
                        for e in d["elements"] if e["elementId"] == ids["lie"])
    enregistrer(page)
    avant = lire()
    reliee = [b for b in avant["bindings"] if b["seriesId"]]
    assert len(reliee) == 1
    ouvrir_personnaliser(page, ids, "lie")
    page.locator(".dm-panel-customize [data-dm-section=texts]").click()
    noeud(page, ids["lie"]).locator(".dm-workspace-chart__title").dblclick()   # P10-06 : édition directe
    titre = noeud(page, ids["lie"]).locator(".dm-chart-text-edit")
    titre.fill("Graphique relié")
    titre.press("Enter")
    page.locator("#dm-workspace-ptab-data").click()                                     # Données : la liaison est là
    # P9-06 : sidebar Données des graphiques (onglets masqués, arbitrage Q2) ; Personnaliser rouvert par le ruban
    page.wait_for_selector(".dm-cdp[data-step=grid]")
    assert page.locator(".dm-cdp .dm-cdp-choice__text span").filter(has_text="ZZAP XX").count() >= 1
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Personnaliser", exact=True).click()
    assert page.locator(f".dm-panel-customize[data-dm-element-id='{ids['lie']}']").count() == 1
    enregistrer(page)
    apres = lire()
    assert apres["bindings"] == avant["bindings"] and apres["content"] == avant["content"]   # liaisons et données intactes
    assert apres["style"]["title"] == "Graphique relié"


def test_navigation_graphique_tableau_graphique_sans_onglet_fantome(atelier):
    page, ids = atelier
    ouvrir_personnaliser(page, ids, "libre")
    for cle in ("tableau", "texte", "forme", "image"):
        selectionner(page, ids, cle)
        page.wait_for_function("() => !document.querySelector('.dm-panel-customize')")
        assert page.locator(".dm-workspace-panel [data-dm-ident=name]").is_visible()      # Données, sans onglets
        assert not page.locator("[data-ref=panelTabs]").is_visible()
        onglet(page, "Accueil")
        assert bouton(page, "Personnaliser").count() == 0
        noeud(page, ids["libre"]).click()                                                # retour au graphique
        # P9-06 (arbitrage Q2) : sidebar Données des graphiques, onglets masqués comme pour les tableaux ;
        # Personnaliser reste accessible par le ruban (vérifié ci-dessous)
        page.wait_for_selector(".dm-workspace-panel .dm-cdp[data-step=grid]")
        assert not page.locator("[data-ref=panelTabs]").is_visible()
        onglet(page, "Accueil")
        assert bouton(page, "Personnaliser").count() == 1
    bouton(page, "Personnaliser").click()
    assert page.locator(f".dm-panel-customize[data-dm-element-id='{ids['libre']}']").count() == 1
    noeud(page, ids["forme"]).click()
    page.keyboard.press("Enter")                                                         # Entrée sur une forme : Données
    assert not personnaliser_visible(page)
    page.reload()                                                                        # rechargement : rien ne réapparaît
    page.wait_for_selector(f"[data-dm-element-id='{ids['forme']}']")
    noeud(page, ids["forme"]).click()
    assert page.locator(".dm-panel-customize").count() == 0
