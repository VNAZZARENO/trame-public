"""Parcours financier COMPLET sur un jeu SYNTHÉTIQUE (faux DataLoader, dossier temporaire) — retour utilisateur du 20/10.

Créer un tableau, relier 4 cellules à des séries fictives, mettre en forme cellules reliées et libres (police, couleurs,
remplissage, bordures, ligne entière, colonne), enregistrer, recharger, PUBLIER de nouvelles valeurs dans le faux
DataLoader, actualiser chaque liaison (Données › Remplacer par la même série) et vérifier : valeurs à jour, styles,
bindingId, seriesId, universeId et libellés intacts. N'est PAS une validation du véritable DataLoader.
"""
import copy

import pytest

import faux_dataloader_finance as fin
from test_panneau_donnees import _lancer_trame
from test_personnalisation import enregistrer, noeud
from test_task07_avance import relier
from aides_ruban import choisir_couleur

RUBAN = ".dm-workspace-ribbon"
CREER = """async el => {
  const cree = await (await fetch('api/projets', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({nom: 'Finance synthétique (test)', auteur: 'Test'})})).json();
  const p = await (await fetch('api/projets/' + cree.projectId)).json();
  p.slides[0].elements = [el];
  const r = await fetch('api/projets/' + p.projectId, {method: 'PUT', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
  if (!r.ok) throw new Error(await r.text());
  return p.projectId;
}"""


@pytest.fixture(scope="module")
def finance_serveur(tmp_path_factory):
    faux, url = fin.demarrer()
    fin.poser_version(1)
    serveur, adresse = _lancer_trame(tmp_path_factory.mktemp("finance"), url)
    yield adresse
    serveur.should_exit = True
    faux.shutdown()
    fin.poser_version(1)


@pytest.fixture
def finance(navigateur, finance_serveur):
    contexte = navigateur.new_context(viewport={"width": 1600, "height": 950})
    contexte.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = contexte.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{finance_serveur}/donnees")
    page.wait_for_function("window.DeckMaker && DeckMaker.utils")
    tab = fin.tableau_finance()
    tickers = tab.pop("_tickers")
    pid = page.evaluate(CREER, tab)
    page.goto(f"{finance_serveur}/projets/{pid}")
    page.wait_for_selector("[data-dm-element-id='el-fin'] td")
    yield page, pid, tickers
    contexte.close()
    assert not erreurs, f"Erreurs JavaScript : {erreurs}"


def td(page, row, col):
    return noeud(page, "el-fin").locator(f"td[data-dm-row='{row}'][data-dm-col='{col}']")


def onglet(page, nom):
    page.locator(RUBAN).get_by_role("tab", name=nom, exact=True).click()


def bouton(page, nom):
    return page.locator(RUBAN).get_by_role("button", name=nom, exact=True)


def menu(page, libelle):
    page.locator(".dm-workspace-menu:not(.dm-anim-sortie)").get_by_role("menuitem", name=libelle, exact=True).click()


def tableau(page, pid):
    p = page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)
    return next(e for s in p["slides"] for e in s["elements"] if e["elementId"] == "el-fin")


def plage(page, debut, fin_):
    td(page, *debut).click()
    td(page, *fin_).click(modifiers=["Shift"])


def actualiser(page, tickers):
    """« Actualiser » une liaison = la remplacer par la même série (Données › Remplacer) : dernière valeur relue."""
    for rang, ticker in enumerate(tickers):
        onglet(page, "Accueil")
        relier(page, "el-fin", rang, ticker)


def test_parcours_financier_complet_avec_actualisation(finance):
    page, pid, tickers = finance
    # 1-2. relier les 4 cellules « Dernier » aux séries fictives (version 1 des valeurs)
    actualiser(page, tickers)
    enregistrer(page)
    e = tableau(page, pid)
    assert [r["cells"]["c2"]["value"] for r in e["content"]["rows"]] == [fin.derniere(t, 1) for t in tickers]
    liaisons = copy.deepcopy(e["bindings"])
    assert [b["seriesId"] for b in liaisons] == [fin.serie_id(t) for t in tickers]
    libres = [[r["cells"][c] for c in ("c1", "c3", "c4")] for r in e["content"]["rows"]]

    # 3. styles sur les cellules reliées (colonne c2) et libres
    plage(page, ("r1", "c2"), ("r4", "c2"))
    onglet(page, "Accueil")
    page.locator(f"{RUBAN} select[aria-label='Police']").select_option("Georgia")
    bouton(page, "Gras").click()
    choisir_couleur(page, "Remplissage", "#dce6f5")
    bouton(page, "Style des bordures").click()
    menu(page, "Épaisseur : 2 pt")
    bouton(page, "Bordures").click()
    menu(page, "Bordure extérieure")
    plage(page, ("r1", "c4"), ("r4", "c4"))
    bouton(page, "Italique").click()
    choisir_couleur(page, "Couleur du texte", "#96174b")
    td(page, "r3", "c1").click()
    onglet(page, "Création de tableau")
    choisir_couleur(page, "Remplissage de la ligne", "#f2f4f7")
    bouton(page, "Colonne centrée").click()

    # 4. enregistrer et recharger
    enregistrer(page)
    avant = tableau(page, pid)
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-fin'] td")
    assert tableau(page, pid) == avant
    assert "Georgia" in td(page, "r2", "c2").evaluate("n => n.style.fontFamily")
    styles_avant = copy.deepcopy(avant["style"])
    assert styles_avant["cellStyles"]["r1"]["c2"]["borders"]["top"]["widthPt"] == 2
    assert avant["bindings"] == liaisons, "la mise en forme n'a touché aucune liaison"

    # 5-6. nouvelles valeurs publiées par le faux DataLoader, puis actualisation des 4 liaisons
    fin.poser_version(2)
    try:
        actualiser(page, tickers)
        enregistrer(page)
    finally:
        fin.poser_version(1)
    apres = tableau(page, pid)
    assert [r["cells"]["c2"]["value"] for r in apres["content"]["rows"]] == [fin.derniere(t, 2) for t in tickers], "valeurs actualisées"
    assert [r["cells"]["c2"]["bindingId"] for r in apres["content"]["rows"]] == [b["bindingId"] for b in liaisons]
    assert apres["bindings"] == liaisons, "bindingId, seriesId, universeId et libellés identiques"
    assert apres["style"] == styles_avant, "styles utilisateur conservés après actualisation"
    assert [[r["cells"][c] for c in ("c1", "c3", "c4")] for r in apres["content"]["rows"]] == libres, "cellules libres intactes"
    assert td(page, "r1", "c2").inner_text().strip() == "104,90", "rendu : nouvelle valeur au format de la colonne"

    # 7. une opération de style n'efface aucune liaison : effacer la mise en forme et Suppr sur les cellules reliées
    plage(page, ("r1", "c2"), ("r4", "c2"))
    onglet(page, "Accueil")
    bouton(page, "Effacer la mise en forme").click()
    page.keyboard.press("Delete")
    enregistrer(page)
    final = tableau(page, pid)
    assert final["bindings"] == liaisons
    assert [r["cells"]["c2"]["value"] for r in final["content"]["rows"]] == [fin.derniere(t, 2) for t in tickers], "Suppr ne vide pas une cellule reliée"
    assert "c2" not in final["style"].get("cellStyles", {}).get("r1", {}), "seule la mise en forme a été effacée"
