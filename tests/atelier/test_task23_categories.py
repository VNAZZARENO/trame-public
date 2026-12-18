"""TASK 23 (P05, TM-006) — catégories des favoris : création visible dans la navigation, classement, persistance.

Les catégories sont propres au navigateur (localStorage « trame-favoris », source unique, sans backend). Chaque test
part d'un stockage vide, sur le vrai serveur Trame de test (données temporaires), dans Edge.
"""
import pytest

from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader

CREER = """async noms => {
  const ids = [];
  for (const nom of noms) {
    const r = await fetch('api/projets', {method: 'POST', headers: {'Content-Type': 'application/json'},
                                          body: JSON.stringify({nom, auteur: 'Test'})});
    ids.push((await r.json()).projectId);
  }
  return ids;
}"""
NOUVELLE = ".favoris-modale [data-nouvelle-cat] [name=libelle]"


@pytest.fixture(scope="module")
def projets(navigateur, trame):  # noqa: F811
    """12 présentations de test (au-delà des 10 favoris de la barre latérale)."""
    page = navigateur.new_page()
    page.goto(f"{trame}/donnees")
    ids = page.evaluate(CREER, [f"Test catégories {i:02d}" for i in range(1, 13)])
    page.close()
    return ids


@pytest.fixture
def accueil(navigateur, trame, projets):  # noqa: F811
    contexte = navigateur.new_context(viewport={"width": 1500, "height": 950})
    contexte.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = contexte.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{trame}/?vue=historique")      # l'accueil ne montre que les 8 plus récentes ; l'historique, toutes
    page.wait_for_selector("#vue-historique [data-favori]")
    yield page
    contexte.close()
    assert not erreurs, f"Erreurs JavaScript : {erreurs}"


def etat(page):
    return page.evaluate("() => JSON.parse(localStorage.getItem('trame-favoris') || 'null')")


def libelles(page):
    return [c["libelle"] for c in (etat(page) or {"categories": []})["categories"]]


def barre(page):
    """Contenu de « Mes favoris » dans la barre latérale : ('cat', nom, compteur) ou ('fav', libellé), dans l'ordre."""
    return page.evaluate("""() => [...document.querySelectorAll('#favoris-rapides > *')].map(n =>
        n.classList.contains('favoris-categorie')
          ? ['cat', n.querySelector('.favoris-categorie-nom').textContent, Number(n.querySelector('.favoris-compteur').textContent)]
          : n.matches('a.nav-item') ? ['fav', n.querySelector('.nav-label').textContent.trim()] : ['autre', n.textContent.trim()])""")


def favoris(page, *noms):
    """Met ces présentations en favori par l'étoile de l'accueil (vue courante)."""
    for nom in noms:
        page.locator("#vue-historique [data-id]").filter(has_text=nom).first.locator("[data-favori]").click()


def gerer(page):
    page.click("#favoris-gerer")
    page.wait_for_selector(".favoris-modale")


def statut(page):
    return page.locator(".favoris-statut").inner_text()


def fermer(page):
    page.click(".favoris-modale [data-fermer]")
    page.wait_for_selector(".favoris-modale", state="detached")


def test_categorie_creee_visible_tout_de_suite_dans_la_navigation(accueil):
    page = accueil
    favoris(page, "Test catégories 01", "Test catégories 02")
    assert barre(page) == [["fav", "Test catégories 01"], ["fav", "Test catégories 02"]]   # sans catégorie : liste d'avant
    gerer(page)
    page.fill(NOUVELLE, "Clients")
    page.click(".favoris-modale [data-nouvelle-cat] button[type=submit]")      # « Ajouter » à la souris
    assert statut(page).startswith("Catégorie « Clients » ajoutée")
    # visible dans la barre latérale pendant que la fenêtre est encore ouverte (catégorie vide, compteur 0)
    assert barre(page) == [["cat", "Clients", 0], ["cat", "Sans catégorie", 2],
                           ["fav", "Test catégories 01"], ["fav", "Test catégories 02"]]
    page.fill(NOUVELLE, "Interne")
    page.press(NOUVELLE, "Enter")                                                   # Entrée
    assert libelles(page) == ["Clients", "Interne"]
    assert page.evaluate("() => document.activeElement.name") == "libelle"         # enchaînement au clavier
    assert [b[1] for b in barre(page) if b[0] == "cat"] == ["Clients", "Interne", "Sans catégorie"]


def test_classer_reaffecter_compteurs_et_persistance_apres_f5(accueil):
    page = accueil
    favoris(page, "Test catégories 01", "Test catégories 02", "Test catégories 03")
    gerer(page)
    for nom in ("Clients", "Interne"):
        page.fill(NOUVELLE, nom)
        page.press(NOUVELLE, "Enter")
    selects = page.locator(".favoris-modale select[data-categorie]")
    selects.nth(0).select_option(label="Clients")
    selects.nth(1).select_option(label="Clients")
    selects.nth(2).select_option(label="Interne")
    compteurs = lambda: page.locator(".favoris-modale [data-cat] .favoris-compteur").all_inner_texts()
    assert compteurs() == ["2", "1"]
    selects.nth(1).select_option(label="Interne")                                    # réaffectation
    assert compteurs() == ["1", "2"]
    attendu = [["cat", "Clients", 1], ["fav", "Test catégories 01"],
               ["cat", "Interne", 2], ["fav", "Test catégories 02"], ["fav", "Test catégories 03"]]
    assert barre(page) == attendu
    fermer(page)
    page.reload()
    page.wait_for_selector("#vue-historique [data-favori]")
    assert barre(page) == attendu                                                    # F5
    gerer(page)
    assert compteurs() == ["1", "2"] and libelles(page) == ["Clients", "Interne"]


def test_fermeture_et_reouverture_du_navigateur(accueil, navigateur, trame):  # noqa: F811
    page = accueil
    favoris(page, "Test catégories 04")
    gerer(page)
    page.fill(NOUVELLE, "Archivé")
    page.press(NOUVELLE, "Enter")
    page.locator(".favoris-modale select[data-categorie]").first.select_option(label="Archivé")
    fermer(page)
    profil = page.context.storage_state()          # le profil du navigateur, gardé sur disque à sa fermeture
    page.context.close()
    contexte = navigateur.new_context(storage_state=profil)
    page2 = contexte.new_page()
    page2.goto(f"{trame}/?vue=historique")
    page2.wait_for_selector("#vue-historique [data-favori]")
    assert barre(page2) == [["cat", "Archivé", 1], ["fav", "Test catégories 04"]]
    contexte.close()


def test_nom_vide_doublon_long_et_caracteres_speciaux(accueil):
    page = accueil
    gerer(page)
    page.fill(NOUVELLE, "   ")
    page.press(NOUVELLE, "Enter")
    assert libelles(page) == [] and statut(page) == "Indiquez un nom de catégorie."
    page.fill(NOUVELLE, "Clients")
    page.press(NOUVELLE, "Enter")
    page.fill(NOUVELLE, "  clients  ")                                                # doublon : casse et espaces ignorés
    page.press(NOUVELLE, "Enter")
    assert libelles(page) == ["Clients"] and statut(page) == "La catégorie « Clients » existe déjà."
    assert page.locator(NOUVELLE).input_value() == "  clients  "                      # saisie gardée pour correction
    page.fill(NOUVELLE, "<b>R&D</b> « été » 'x' \"y\"")
    page.press(NOUVELLE, "Enter")
    page.evaluate("v => { const c = document.querySelector('.favoris-modale [data-nouvelle-cat] [name=libelle]'); c.value = v; }", "L" * 75)
    page.press(NOUVELLE, "Enter")                                                       # plus de 60 caractères : coupé
    assert libelles(page) == ["Clients", "<b>R&D</b> « été » 'x' \"y\"", "L" * 60]
    textes = [b[1] for b in barre(page) if b[0] == "cat"]
    assert textes == ["Clients", "<b>R&D</b> « été » 'x' \"y\"", "L" * 60]               # texte, jamais du HTML
    assert page.locator("#favoris-rapides b").count() == 0
    largeur = page.locator("#favoris-rapides .favoris-categorie").nth(2).evaluate("n => n.scrollWidth <= n.clientWidth + 1")
    assert largeur                                                                      # nom long coupé par « … »


def test_renommer_et_supprimer(accueil):
    page = accueil
    favoris(page, "Test catégories 05")
    gerer(page)
    for nom in ("Clients", "Interne"):
        page.fill(NOUVELLE, nom)
        page.press(NOUVELLE, "Enter")
    page.locator(".favoris-modale select[data-categorie]").first.select_option(label="Clients")
    renom = page.locator(".favoris-modale [data-cat] [data-libelle]")
    renom.nth(0).fill("Clients VIP")
    renom.nth(0).press("Tab")
    assert libelles(page) == ["Clients VIP", "Interne"]
    assert ["cat", "Clients VIP", 1] in barre(page)
    assert page.locator(".favoris-modale select[data-categorie] option:checked").inner_text() == "Clients VIP"
    renom.nth(1).fill("clients vip")                                                    # doublon refusé
    renom.nth(1).press("Tab")
    assert libelles(page) == ["Clients VIP", "Interne"] and renom.nth(1).input_value() == "Interne"
    assert statut(page) == "La catégorie « Clients VIP » existe déjà. Nom précédent conservé."
    renom.nth(1).fill("")                                                               # vide refusé
    renom.nth(1).press("Tab")
    assert libelles(page) == ["Clients VIP", "Interne"] and renom.nth(1).input_value() == "Interne"
    page.locator(".favoris-modale [data-cat]").first.locator("[data-supprimer-cat]").click()
    assert libelles(page) == ["Interne"]
    assert statut(page) == "Catégorie « Clients VIP » supprimée ; ses favoris passent en « Sans catégorie »."
    assert etat(page)["favoris"][0]["categorie"] == ""
    assert barre(page) == [["cat", "Interne", 0], ["cat", "Sans catégorie", 1], ["fav", "Test catégories 05"]]


@pytest.mark.parametrize("facon", ["bouton Fermer", "Échap", "clic extérieur", "croix"])
def test_seuls_ajouter_et_entree_creent_une_categorie(accueil, facon):
    """Choix (23/10) : un nom tapé puis fermeture (de quelque façon) n'est PAS créé ; la notification le dit."""
    page = accueil
    favoris(page, "Test catégories 06")
    gerer(page)
    page.fill(NOUVELLE, "Clients")
    page.press(NOUVELLE, "Enter")                                                       # Entrée : créée
    page.fill(NOUVELLE, "Brouillon")                                                    # tapé, sans « Ajouter » ni Entrée
    if facon == "bouton Fermer":
        page.click(".favoris-modale [data-fermer]")
    elif facon == "Échap":
        page.keyboard.press("Escape")
    elif facon == "clic extérieur":
        page.mouse.click(5, 5)                                                          # sur le voile, hors de la fenêtre
    else:
        page.click(".favoris-modale .modal-close")
    page.wait_for_selector(".favoris-modale", state="detached")                         # fermée au premier geste
    assert libelles(page) == ["Clients"]                                                # « Brouillon » non créée
    assert [b[1] for b in barre(page) if b[0] == "cat"] == ["Clients", "Sans catégorie"]
    assert page.locator("#toast").inner_text() == "Catégorie « Brouillon » non créée : utilisez « Ajouter » ou Entrée."
    page.reload()
    page.wait_for_selector("#vue-historique [data-favori]")
    assert libelles(page) == ["Clients"]                                                # rien d'enregistré en douce


def test_fermeture_sans_saisie_ni_notification_et_alias_en_cours_garde(accueil):
    page = accueil
    favoris(page, "Test catégories 07")
    gerer(page)
    page.fill(NOUVELLE, "   ")                                                          # blanc : rien à signaler
    page.locator(".favoris-modale [data-alias]").first.fill("Mon favori")              # modification en cours puis Échap
    page.keyboard.press("Escape")
    page.wait_for_selector(".favoris-modale", state="detached")
    assert etat(page)["favoris"][0]["alias"] == "Mon favori" and ["fav", "Mon favori"] in barre(page)
    assert "non créée" not in page.locator("#toast").inner_text()
    assert libelles(page) == []


def test_stockage_indisponible_erreur_explicite_sans_categorie_fantome(accueil):
    page = accueil
    gerer(page)
    page.evaluate("() => { Storage.prototype.setItem = function () { throw new Error('quota'); }; }")
    page.fill(NOUVELLE, "Clients")
    page.press(NOUVELLE, "Enter")
    assert statut(page) == "Catégorie non enregistrée : stockage du navigateur indisponible."
    assert page.locator(".favoris-modale [data-cat]").count() == 0                     # rien d'affiché comme créé
    assert [b for b in barre(page) if b[0] == "cat"] == []
    assert "stockage du navigateur indisponible" in page.locator("#toast").inner_text()


def test_navigation_clavier_complete(accueil):
    page = accueil
    page.focus("#favoris-gerer")
    page.keyboard.press("Enter")
    page.wait_for_selector(".favoris-modale")
    assert page.evaluate("() => document.activeElement.matches('[data-fermer]')")
    page.focus(NOUVELLE)
    page.keyboard.type("Clavier")
    page.keyboard.press("Enter")
    page.keyboard.type("Second")
    page.keyboard.press("Enter")
    assert libelles(page) == ["Clavier", "Second"]
    page.keyboard.press("Escape")
    page.wait_for_selector(".favoris-modale", state="detached")
    assert [b[1] for b in barre(page) if b[0] == "cat"] == ["Clavier", "Second"]


def test_favoris_sans_regression_limite_vues_et_barre_repliee(accueil, projets):
    page = accueil
    # 12 favoris (2 au-delà de la barre), 2 catégories : les 10 premiers dans l'ordre d'affichage, puis « 2 autre(s) »
    etat_initial = {"favoris": [{"projectId": pid, "nom": f"Test catégories {i:02d}", "alias": "", "categorie": "cat-b" if i <= 3 else ""}
                                for i, pid in enumerate(projets, start=1)],
                    "categories": [{"id": "cat-a", "libelle": "Vide"}, {"id": "cat-b", "libelle": "Trois"}]}
    page.evaluate("e => localStorage.setItem('trame-favoris', JSON.stringify(e))", etat_initial)
    page.reload()
    page.wait_for_selector("#vue-historique [data-favori]")
    b = barre(page)
    assert [x for x in b if x[0] == "cat"] == [["cat", "Vide", 0], ["cat", "Trois", 3], ["cat", "Sans catégorie", 9]]
    assert len([x for x in b if x[0] == "fav"]) == 10
    assert page.locator("#favoris-plus .nav-label").inner_text() == "2 autre(s) favori(s)…"
    # étoile : vue catalogue puis vue en lignes, la barre suit
    for vue in ("catalogue", "lignes"):
        page.locator("#vue-historique [data-vue='%s']" % vue).click()
        etoile = page.locator("#vue-historique [data-favori]").first
        avant = len(etat(page)["favoris"])
        etoile.click()
        assert len(etat(page)["favoris"]) == avant - 1
        etoile.click()
        assert len(etat(page)["favoris"]) == avant
    # ordre ↑ / ↓ et « Retirer » dans la fenêtre : inchangés
    gerer(page)
    ordre = [f["projectId"] for f in etat(page)["favoris"]]      # l'étoile ci-dessus a pu en déplacer un en fin de liste
    page.locator(".favoris-modale tr[data-id]").nth(1).locator("[data-monter]").click()
    assert [f["projectId"] for f in etat(page)["favoris"]] == [ordre[1], ordre[0]] + ordre[2:]
    page.locator(".favoris-modale tr[data-id]").first.locator("[data-retirer]").click()
    assert len(etat(page)["favoris"]) == 11
    fermer(page)
    # barre repliée : en-têtes de catégorie masqués comme les libellés, icônes des favoris visibles
    page.click("#sidebar-collapse")
    assert page.locator("#favoris-rapides .favoris-categorie").first.is_hidden()
    assert page.locator("#favoris-rapides a.nav-item").first.is_visible()
    page.click("#sidebar-collapse")
    assert page.locator("#favoris-rapides .favoris-categorie").first.is_visible()
