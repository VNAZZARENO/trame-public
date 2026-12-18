"""RECETTE FONCTIONNELLE « Mes thèmes » (P10-16, clôture) dans la VRAIE application TRAME, hors pytest : instance isolée (dossier temporaire, port libre,
faux DataLoader local), Edge piloté UNIQUEMENT par l'interface (ruban, panneau, boutons, champs, F5, bouton Mode sombre). Parcours en 25 points de la
mission ; captures à chaque étape + journal JSON. Usage : python tests/recette_p10_16_mes_themes_application_reelle.py <dossier_preuves>"""
import json
import sys
import tempfile
import threading
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RACINE), str(RACINE / "tests"), str(RACINE / "tests" / "atelier")]

from playwright.sync_api import sync_playwright, expect  # noqa: E402
from conftest import ServeurLocal  # noqa: E402
from test_panneau_donnees import _FauxDataLoader, _lancer_trame, CREER_PROJET, GRAPHE, CELLULE  # noqa: E402

SORTIE = Path(sys.argv[1]); SORTIE.mkdir(parents=True, exist_ok=True)
DLG = ".dm-theme-dialog"
journal, n = [], [0]


def etape(page, titre, controle=None):
    n[0] += 1
    nom = f"{n[0]:02d}-{titre}"
    page.screenshot(path=str(SORTIE / (nom + ".png")), animations="disabled")
    ok = True if controle is None else bool(controle)
    journal.append({"etape": nom, "verification": ok})
    print(("OK  " if ok else "ECHEC ") + nom, flush=True)
    return ok


faux = ServeurLocal(("127.0.0.1", 0), _FauxDataLoader)
threading.Thread(target=faux.serve_forever, daemon=True).start()
serveur, adresse = _lancer_trame(Path(tempfile.mkdtemp(prefix="trame_recette_mes_themes_")), f"http://127.0.0.1:{faux.server_address[1]}/api")
print("Instance TRAME isolée :", adresse, flush=True)
code = 1
with sync_playwright() as pw:
    nav = pw.chromium.launch(channel="msedge")
    page = nav.new_context(viewport={"width": 1500, "height": 900}).new_page()
    page.context.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Recette'))")
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{adresse}/donnees")
    page.wait_for_function("window.DeckMaker && DeckMaker.utils")
    projet, graphe, tableau = page.evaluate(CREER_PROJET, [GRAPHE, CELLULE])
    page.goto(f"{adresse}/projets/{projet}")
    page.wait_for_selector(f"[data-dm-element-id='{graphe}']")
    modele = lambda: page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", projet)
    catalogue = lambda: page.evaluate("() => fetch('api/themes').then(r => r.json())")
    d = page.locator(DLG)
    th = lambda k: d.locator(f"[data-dm-th='{k}']")
    item = lambda nom: d.locator(f"[data-dm-th=lib-item][title=\"{nom}\"]")
    sauver = lambda: d.get_by_role("button", name="Sauvegarder le thème").locator("visible=true").click()
    statut = lambda: d.locator("p[role=status]").locator("visible=true").last
    def ouvrir_depuis_tableau():
        page.locator(f".dm-workspace-slide [data-dm-element-id='{tableau}'] table tbody tr:nth-child(1) td:nth-child(1)").click()
        page.locator(".dm-workspace-ribbon").get_by_role("tab", name="Accueil", exact=True).click()
        page.locator(".dm-workspace-ribbon").get_by_role("button", name="Thèmes", exact=True).click()
        page.get_by_role("menuitem", name="Thèmes personnalisés…", exact=True).click()
        expect(th("grid")).to_be_visible()
    avant = json.dumps(modele(), sort_keys=True)
    ok = etape(page, "trame-ouvert")                                                                                      # 1
    ouvrir_depuis_tableau()                                                                                                # 2
    ok &= etape(page, "panneau-mes-themes-vide", th("lib").is_visible() and "Aucun thème enregistré" in th("lib").inner_text() and th("lib-count").inner_text() == "0")   # 3
    th("lib-new").click(); th("name").fill("Recette tableau A")                                                             # 4
    d.locator("[data-dm-th=grid] td[data-i='0']").click(); th("bold").click()
    bg = th("bg-hex"); bg.fill("#DDEEFF"); bg.press("Enter")
    sauver(); expect(th("status")).to_contain_text("enregistré")                                                           # 5
    a = next(t for t in catalogue()["themes"] if t["name"] == "Recette tableau A")
    ok &= etape(page, "tableau-cree-dans-la-liste", item("Recette tableau A").count() == 1 and th("lib-count").inner_text() == "1")   # 6
    th("lib-new").click(); th("name").fill("Autre tableau"); sauver(); expect(th("status")).to_contain_text("enregistré")
    th("lib-search").fill("RECETTE")                                                                                       # 7
    ok &= etape(page, "recherche", item("Recette tableau A").count() == 1 and item("Autre tableau").count() == 0 and "1 résultat sur 2" in th("lib-filtre").inner_text())
    item("Recette tableau A").click()                                                                                      # 8
    ok &= etape(page, "charge-depuis-filtre", th("name").input_value() == "Recette tableau A" and item("Recette tableau A").get_attribute("aria-pressed") == "true")
    th("lib-duplicate").click()                                                                                            # 9
    ok &= etape(page, "dupliquer-copie-de-travail", th("name").input_value() == "Recette tableau A — copie" and len(catalogue()["themes"]) == 2)
    d.locator("[data-dm-th=grid] td[data-i='2']").click(); th("bold").click()                                              # 10
    sauver(); expect(th("status")).to_contain_text("enregistré")                                                           # 11
    c = catalogue(); copie = next(t for t in c["themes"] if t["name"] == "Recette tableau A — copie")
    ok &= etape(page, "original-et-copie", next(t for t in c["themes"] if t["id"] == a["id"]) == a and copie["id"] != a["id"]
                and copie["cells"][0] == a["cells"][0] and copie["cells"][2].get("bold") is True)                          # 12
    th("lib-search").fill("")
    th("lib-rename").click()                                                                                               # 13
    ok &= etape(page, "renommer-champ-selectionne", "Saisissez le nouveau nom" in th("status").inner_text())
    th("name").fill("Recette tableau B"); sauver(); expect(th("status")).to_contain_text("enregistré")                       # 14
    th("close").click(); expect(d).to_have_count(0)
    page.reload(); page.wait_for_selector(f"[data-dm-element-id='{tableau}']")                                              # 15
    ouvrir_depuis_tableau()
    b = next(t for t in catalogue()["themes"] if t["id"] == copie["id"])
    ok &= etape(page, "apres-F5-renomme", item("Recette tableau B").count() == 1 and b == dict(copie, name="Recette tableau B"))   # 16
    item("Recette tableau B").click(); th("lib-remove").click()                                                            # 17
    page.get_by_role("alertdialog").get_by_role("button", name="Annuler", exact=True).click()
    ok &= etape(page, "suppression-annulee", len(catalogue()["themes"]) == 3)
    th("lib-remove").click()                                                                                               # 18
    ok &= etape(page, "confirmation-suppression", "Recette tableau B" in page.get_by_role("alertdialog").text_content())
    page.get_by_role("alertdialog").get_by_role("button", name="Supprimer le thème", exact=True).click()
    expect(th("status")).to_contain_text("supprimé")
    c = catalogue()
    ok &= etape(page, "bon-theme-supprime", sorted(t["name"] for t in c["themes"]) == ["Autre tableau", "Recette tableau A"] and next(t for t in c["themes"] if t["id"] == a["id"]) == a)   # 19
    th("tab-chart").click()                                                                                                # 20 : Graphiques
    th("lib-new").click()
    d.get_by_label("Nom du thème graphique").fill("Recette graphique")
    s1 = d.locator(".dm-theme-charts").get_by_label("Couleur de la série 1", exact=True); s1.fill("#C00000"); s1.press("Enter")
    sauver(); expect(statut()).to_contain_text("enregistré")
    g = next(t for t in catalogue()["chartThemes"] if t["name"] == "Recette graphique")
    th("lib-duplicate").click()
    d.get_by_label("Nom du thème graphique").fill("Recette graphique bis"); sauver(); expect(statut()).to_contain_text("enregistré")
    item("Recette graphique bis").click(); th("lib-rename").click()
    d.get_by_label("Nom du thème graphique").fill("Recette graphique ter"); sauver(); expect(statut()).to_contain_text("enregistré")
    c = catalogue(); bis = next(t for t in c["chartThemes"] if t["name"] == "Recette graphique ter")
    ok &= etape(page, "graphiques-creer-dupliquer-renommer", next(t for t in c["chartThemes"] if t["id"] == g["id"]) == g and bis["id"] != g["id"] and bis["style"] == g["style"])
    th("lib-remove").click(); page.get_by_role("alertdialog").get_by_role("button", name="Supprimer le thème", exact=True).click()
    expect(statut()).to_contain_text("supprimé")
    ok &= etape(page, "graphiques-supprime", [t["name"] for t in catalogue()["chartThemes"]] == ["Recette graphique"])
    th("visualise").click()                                                                                                # 21
    ok &= etape(page, "visualiser-on", "MSCI World" in d.locator(".dm-theme-charts__stage svg").text_content())
    th("visualise").click()
    item("Recette graphique").click()                                                                                      # 22
    s1 = d.locator(".dm-theme-charts").get_by_label("Couleur de la série 1", exact=True); s1.fill("#00AA00"); s1.press("Enter")
    th("lib-new").click()
    ok &= etape(page, "brouillon-protege", page.get_by_role("alertdialog").is_visible())
    page.get_by_role("alertdialog").get_by_role("button", name="Revenir à l'édition", exact=True).click()
    ok &= s1.input_value() == "#00AA00" and item("Recette graphique").get_attribute("aria-pressed") == "true"
    d.get_by_role("button", name="Fermer", exact=True).locator("visible=true").click()
    page.get_by_role("alertdialog").get_by_role("button", name="Abandonner", exact=True).click()
    expect(d).to_have_count(0)
    ok &= next(t for t in catalogue()["chartThemes"] if t["name"] == "Recette graphique") == g
    # liste longue et noms longs (catalogue synthétique ajouté par l'API de l'application, puis rechargement)
    cat = catalogue()
    cat["chartThemes"] += [{"id": f"long-{i}", "name": f"Thème synthétique n° {i:02d} au nom volontairement long pour le panneau", "style": {"palette": ["#112233", "#AA0000", "#00AA00"]}} for i in range(14)]
    assert page.evaluate("async c => (await fetch('api/themes', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ catalog: c, base: c.revision }) })).ok", cat)
    page.reload(); page.wait_for_selector(f"[data-dm-element-id='{tableau}']")
    sombre = page.get_by_role("button", name="Mode sombre", exact=True); sombre.click()                                    # 23
    ouvrir_depuis_tableau()
    ok &= etape(page, "mode-sombre-tableaux", page.evaluate("document.documentElement.getAttribute('data-theme')") == "dark")
    th("tab-chart").click()
    expect(th("lib-count")).to_have_text("15")
    debord = d.evaluate("n => { const l = n.querySelector('[data-dm-th=lib]'), li = n.querySelector('[data-dm-th=lib-list]'); return [l.scrollWidth <= l.clientWidth + 1, li.scrollHeight > li.clientHeight]; }")
    ok &= etape(page, "mode-sombre-graphiques-liste-longue", debord[0] and debord[1])
    d.get_by_role("button", name="Fermer", exact=True).locator("visible=true").click(); expect(d).to_have_count(0)
    sombre.click()
    page.set_viewport_size({"width": 900, "height": 620})                                                                  # 24
    ouvrir_depuis_tableau()
    bx = lambda loc: loc.bounding_box()
    dans = lambda loc: (lambda b: b is not None and b["y"] + b["height"] <= 620 and b["x"] + b["width"] <= 900)(bx(loc))
    ok &= etape(page, "petite-fenetre-tableaux", dans(d.get_by_role("button", name="Sauvegarder le thème").locator("visible=true")) and dans(th("lib-remove")) and th("lib").is_visible())
    th("tab-chart").click()
    ok &= etape(page, "petite-fenetre-graphiques", dans(d.get_by_role("button", name="Sauvegarder le thème").locator("visible=true")) and dans(th("lib-remove")))
    d.get_by_role("button", name="Fermer", exact=True).locator("visible=true").click(); expect(d).to_have_count(0)
    ok &= etape(page, "presentation-inchangee", json.dumps(modele(), sort_keys=True) == avant)                               # 25
    ok &= not erreurs
    journal.append({"erreurs_javascript": erreurs, "instance": adresse, "resultat": "PASS" if ok else "ECHEC"})
    (SORTIE / "recette_journal.json").write_text(json.dumps(journal, ensure_ascii=False, indent=1), encoding="utf-8")
    nav.close()
    code = 0 if ok else 1
serveur.should_exit = True
faux.shutdown()
print("RESULTAT :", "PASS" if code == 0 else "ECHEC", flush=True)
sys.exit(code)
