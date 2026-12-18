"""TASK 22 (phase 4, lot 2) — « Configurer » une présentation depuis une carte ou une ligne de l'accueil (P04c).

Nom, mainteneur et suppléant passent par la route existante PUT /api/projets/{id}/registre (une seule requête, même au
double clic) ; favori, catégorie et nom affiché restent dans ce navigateur ; Annuler n'écrit rien ; nom vide refusé.
Test unique de non-régression ; les gestes ont aussi été faits à la main sur un vrai serveur.
"""
from test_panneau_donnees import trame  # noqa: F401 — vrai serveur Trame, données temporaires


def test_configurer_enregistrer_annuler_et_nom_vide(navigateur, trame):  # noqa: F811
    contexte = navigateur.new_context(viewport={"width": 1280, "height": 900})
    contexte.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = contexte.new_page()
    erreurs, ecritures = [], []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.on("request", lambda r: ecritures.append((r.method, r.url.split("/api/")[-1])) if "/api/" in r.url and r.method != "GET" else None)
    page.goto(trame + "/")
    pid = page.evaluate("""async () => (await (await fetch('api/projets', {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({nom: 'Projet à configurer', auteur: 'Test'})})).json()).projectId""")
    page.evaluate("() => Trame.favoris.ajouterCategorie('Clients')")
    page.reload()
    carte = page.locator("#recentes .carte-projet", has_text="Projet à configurer")
    carte.get_by_role("button", name="Configurer", exact=True).click()
    m = page.locator("#modale-config .modal")
    m.locator("[name=nom]").fill("  Projet   configuré ")
    m.locator("[name=mainteneur]").fill("A. B.")
    m.locator("[name=favori]").check()
    m.locator("[name=categorie]").select_option(label="Clients")
    ecritures.clear()
    m.get_by_role("button", name="Enregistrer", exact=True).dblclick()
    page.locator("#recentes .carte-projet", has_text="Projet configuré").wait_for()
    assert ecritures == [("PUT", f"projets/{pid}/registre")], "une seule écriture, par la route existante"
    p = next(x for x in page.evaluate("() => fetch('api/projets').then(r => r.json())") if x["projectId"] == pid)
    assert (p["name"], p["mainteneur"]) == ("Projet configuré", "A. B.")
    fav = page.evaluate("id => Trame.favoris.lister().find(f => f.projectId === id)", pid)
    assert fav and fav["categorie"] == page.evaluate("() => Trame.favoris.categories()[0].id")
    ecritures.clear()
    page.locator("#recentes .carte-projet", has_text="Projet configuré").get_by_role("button", name="Configurer", exact=True).click()
    m.locator("[name=nom]").fill("Abandonné")
    m.get_by_role("button", name="Annuler", exact=True).click()
    page.locator("#recentes .carte-projet", has_text="Projet configuré").get_by_role("button", name="Configurer", exact=True).click()
    m.locator("[name=nom]").fill("   ")
    m.get_by_role("button", name="Enregistrer", exact=True).click()
    assert m.locator("#config-erreur").inner_text() == "Le nom ne peut pas être vide."
    assert ecritures == [], "Annuler et nom vide : aucune écriture"
    contexte.close()
    assert not erreurs, erreurs
