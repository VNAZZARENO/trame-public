"""P9-11 clôture D2 — les favoris (alias, catégorie, place) ne sont jamais supprimés par la synchronisation de l'accueil.

Vraie page d'accueil, vrai serveur Trame, données synthétiques. Preuve = contenu de localStorage['trame-favoris'].
1. Défaut reproduit directement dans Trame.favoris.synchroniser() (projet absent des deux listes).
2. Restauration entre les lectures des deux listes (vraies réponses du serveur, ordre forcé par interception).
3. Mise à la corbeille entre les deux lectures.
4. Réponse partielle, réponse invalide, échec réseau.
5. F5 ; suppression volontaire d'un favori (étoile) toujours effective.
"""
import json
import urllib.request

from playwright.sync_api import expect

from test_panneau_donnees import trame  # noqa: F401


def appel(base, methode, chemin, corps=None):
    req = urllib.request.Request(base + "/api" + chemin, method=methode, data=None if corps is None else json.dumps(corps).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read() or b"null")


def stock(page):
    return page.evaluate("() => JSON.parse(localStorage.getItem('trame-favoris'))")


def sans_marque(st):
    """Préférences de l'utilisateur seules (la marque « corbeille » = masquage temporaire, pas une préférence)."""
    return {"categories": st["categories"], "favoris": [{k: v for k, v in f.items() if k != "corbeille"} for f in st["favoris"]]}


def recharger(page, pid=None):
    page.reload()
    page.wait_for_load_state("networkidle")
    page.wait_for_function("() => window.Trame && !document.querySelector('#recentes .loading-state')")


def test_p9_11_favoris_jamais_supprimes_par_la_synchronisation(navigateur, trame):  # noqa: F811
    base = trame
    a = appel(base, "POST", "/projets", {"nom": "Favori A synthétique", "auteur": "Test"})["projectId"]
    b = appel(base, "POST", "/projets", {"nom": "Favori B synthétique", "auteur": "Test"})["projectId"]
    contexte = navigateur.new_context(viewport={"width": 1440, "height": 900})
    contexte.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = contexte.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    try:
        page.goto(base + "/")
        page.wait_for_selector(f"#recentes [data-id='{a}']")
        page.wait_for_load_state("networkidle")
        # Préférences : A favori avec alias et catégorie, B favori simple
        page.evaluate("""([a, b]) => { const F = Trame.favoris;
            F.basculer({projectId: a, name: 'Favori A synthétique'}); F.basculer({projectId: b, name: 'Favori B synthétique'});
            const cat = F.ajouterCategorie('Catégorie synthétique'); F.modifier(a, {alias: 'Alias A', categorie: cat.id}); }""", [a, b])
        reference = sans_marque(stock(page))
        assert [f["projectId"] for f in reference["favoris"]] == [a, b] and reference["favoris"][0]["alias"] == "Alias A"
        assert reference["favoris"][0]["categorie"] == reference["categories"][0]["id"]

        # 1. Défaut, directement dans synchroniser() : A absent des deux listes (lectures incohérentes)
        projets = appel(base, "GET", "/projets")
        page.evaluate("([p]) => Trame.favoris.synchroniser(p, [])", [[p for p in projets if p["projectId"] != a]])
        st = stock(page)
        assert sans_marque(st) == reference, st   # AVANT : favori A, alias et catégorie perdus
        assert st["favoris"][0]["corbeille"] is True   # masqué temporairement
        expect(page.locator("#favoris-rapides")).not_to_contain_text("Alias A")
        page.evaluate("([p]) => Trame.favoris.synchroniser(p, [])", [projets])
        st = stock(page)
        assert st == reference and "corbeille" not in st["favoris"][0]   # réaffiché, préférences intactes
        expect(page.locator("#favoris-rapides")).to_contain_text("Alias A")
        # réponse invalide : rien touché
        for invalide in ("null", "{}", "undefined"):
            page.evaluate(f"() => Trame.favoris.synchroniser({invalide}, [])")
            assert stock(page) == reference

        # 2. Suppression normale puis restauration entre la lecture des projets actifs et celle de la corbeille
        appel(base, "DELETE", f"/projets/{a}")
        recharger(page, a)
        assert sans_marque(stock(page)) == reference and stock(page)["favoris"][0]["corbeille"] is True
        ordre, lus = [], {}

        def entre_deux(action):
            """Vraie réponse du serveur lue par urllib (bloquant : aucun autre gestionnaire ne s'intercale), puis, après
            la PREMIÈRE lecture seulement, changement d'état côté serveur : la seconde lecture voit le nouvel état."""
            def gerer(route):
                cle = "projets" if route.request.url.endswith("/api/projets") else "corbeille"
                corps = appel(base, "GET", "/" + cle)
                lus[cle] = [p["projectId"] for p in corps]
                ordre.append(cle)
                if len(ordre) == 1:
                    action()   # l'état change ENTRE les deux lectures
                route.fulfill(status=200, content_type="application/json", body=json.dumps(corps))
            return gerer
        restaurer = entre_deux(lambda: appel(base, "POST", f"/corbeille/{a}/restaurer"))
        page.route("**/api/projets", restaurer)
        page.route("**/api/corbeille", restaurer)
        recharger(page, a)
        page.unroute("**/api/projets")
        page.unroute("**/api/corbeille")
        assert ordre == ["projets", "corbeille"] and a not in lus["projets"] and a not in lus["corbeille"], (ordre, lus)   # course reproduite
        st = stock(page)
        assert sans_marque(st) == reference, st
        recharger(page, a)   # lecture suivante, cohérente : favori réaffiché
        assert stock(page) == reference
        expect(page.locator("#favoris-rapides")).to_contain_text("Alias A")

        # 3. Mise à la corbeille entre les deux lectures
        ordre.clear(); lus.clear()
        jeter = entre_deux(lambda: appel(base, "DELETE", f"/projets/{a}"))
        page.route("**/api/projets", jeter)
        page.route("**/api/corbeille", jeter)
        recharger(page, a)
        page.unroute("**/api/projets")
        page.unroute("**/api/corbeille")
        assert ordre == ["projets", "corbeille"] and a in lus["projets"] and a in lus["corbeille"], (ordre, lus)
        assert sans_marque(stock(page)) == reference
        recharger(page, a)
        assert sans_marque(stock(page)) == reference and stock(page)["favoris"][0]["corbeille"] is True
        appel(base, "POST", f"/corbeille/{a}/restaurer")
        recharger(page, a)
        assert stock(page) == reference

        # 4. Réponse partielle (liste vide) puis échec réseau : aucune préférence perdue
        page.route("**/api/projets", lambda r: r.fulfill(status=200, content_type="application/json", body="[]"))
        page.route("**/api/corbeille", lambda r: r.fulfill(status=200, content_type="application/json", body="[]"))
        recharger(page, a)
        page.unroute("**/api/projets")
        page.unroute("**/api/corbeille")
        assert sans_marque(stock(page)) == reference
        page.route("**/api/corbeille", lambda r: r.abort("failed"))
        page.reload()
        page.wait_for_load_state("networkidle")
        page.unroute("**/api/corbeille")
        assert sans_marque(stock(page)) == reference

        # 5. F5 : préférences relues du stockage, favoris réaffichés
        recharger(page, a)
        assert stock(page) == reference
        expect(page.locator("#favoris-rapides")).to_contain_text("Alias A")
        expect(page.locator("#favoris-rapides")).to_contain_text("Favori B synthétique")

        # 6. Suppression volontaire (étoile de la carte) : toujours effective, et définitive après F5
        page.locator(f"#recentes [data-id='{a}'] [data-favori]").first.click()
        assert [f["projectId"] for f in stock(page)["favoris"]] == [b]
        recharger(page, a)
        st = stock(page)
        assert [f["projectId"] for f in st["favoris"]] == [b] and st["categories"] == reference["categories"]
        expect(page.locator("#favoris-rapides")).not_to_contain_text("Alias A")
        assert not erreurs, erreurs
    finally:
        contexte.close()
