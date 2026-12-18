"""RECETTE FONCTIONNELLE P10-16 dans la VRAIE application TRAME (hors pytest) : instance isolée (dossier temporaire, port libre, faux DataLoader local),
navigateur Edge piloté UNIQUEMENT par l'interface (ruban, menus, boutons, champs, F5). Captures à chaque étape + journal JSON des actions et contrôles.
Usage : python tests/recette_p10_16_application_reelle.py <dossier_preuves>     (code retour 0 seulement si toutes les vérifications passent)
Données synthétiques ; aucun serveur officiel, aucun fichier de production."""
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
serveur, adresse = _lancer_trame(Path(tempfile.mkdtemp(prefix="trame_recette_p1016_")), f"http://127.0.0.1:{faux.server_address[1]}/api")
print("Instance TRAME isolée :", adresse, flush=True)
code = 1
with sync_playwright() as pw:
    nav = pw.chromium.launch(channel="msedge")
    ctx = nav.new_context(viewport={"width": 1500, "height": 900})
    ctx.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Recette'))")
    page = ctx.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{adresse}/donnees")
    page.wait_for_function("window.DeckMaker && DeckMaker.utils")
    projet, graphe, tableau = page.evaluate(CREER_PROJET, [GRAPHE, CELLULE])            # présentation synthétique (graphique relié + tableau relié)
    page.goto(f"{adresse}/projets/{projet}")
    page.wait_for_selector(f"[data-dm-element-id='{graphe}']")
    modele = lambda: page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", projet)
    catalogue = lambda: page.evaluate("() => fetch('api/themes').then(r => r.json())")
    avant = json.dumps(modele(), sort_keys=True)
    etape(page, "workspace-initial")
    ok = True
    # --- ouverture depuis le ruban (graphique)
    page.locator(f".dm-workspace-slide [data-dm-element-id='{graphe}']").click()
    page.locator(".dm-workspace-ribbon").get_by_role("tab", name="Création de graphique", exact=True).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Palette").click()
    page.get_by_role("menuitem", name="Thèmes personnalisés…").click()
    d = page.locator(DLG)
    expect(d.locator(".dm-theme-charts")).to_be_visible()
    ok &= etape(page, "editeur-graphiques-ouvert", d.get_by_role("button", name="Sauvegarder le thème").locator("visible=true").count() == 1)
    # --- création d'un thème graphique
    d.get_by_label("Nom du thème graphique").fill("Recette graphique")
    c = d.locator(".dm-theme-charts").get_by_label("Couleur de la série 1", exact=True)
    c.fill("#C00000"); c.press("Enter")
    d.locator(".dm-theme-charts__chips").get_by_role("button", name="Quadrillage", exact=True).click()
    g = d.locator(".dm-theme-charts").get_by_label("Couleur — Quadrillage — axe des valeurs (horizontal)", exact=True)
    g.fill("#00A000"); g.press("Enter")
    d.get_by_role("button", name="Sauvegarder le thème").locator("visible=true").click()
    expect(d.locator("p[role=status]").last).to_contain_text("enregistré")
    cg = [t for t in catalogue()["chartThemes"] if t["name"] == "Recette graphique"]
    ok &= etape(page, "graphique-sauvegarde", len(cg) == 1 and cg[0]["style"]["palette"][0] == "#C00000" and cg[0]["style"]["gridlines"]["value"]["color"] == "#00A000")
    # --- Visualiser ON / OFF
    vis = d.locator("[data-dm-th=visualise]")
    vis.click()
    ok &= etape(page, "visualiser-graphiques-on", "MSCI World" in d.locator(".dm-theme-charts__stage svg").text_content())
    vis.click()
    ok &= etape(page, "visualiser-graphiques-off", "MSCI World" not in d.locator(".dm-theme-charts__stage svg").text_content())
    # --- onglet Tableaux : création
    d.locator("[data-dm-th=tab-table]").click()
    d.locator("[data-dm-th=name]").fill("Recette tableau")
    d.locator("[data-dm-th=grid] td[data-i='0']").click()
    d.locator("[data-dm-th=bold]").click()
    d.get_by_role("button", name="Sauvegarder le thème").locator("visible=true").click()
    expect(d.locator("[data-dm-th=status]")).to_contain_text("enregistré")
    ct = [t for t in catalogue()["themes"] if t["name"] == "Recette tableau"]
    ok &= etape(page, "tableau-sauvegarde", len(ct) == 1 and ct[0]["cells"][0].get("bold") is True)
    vis.click()
    ok &= etape(page, "visualiser-tableaux-on", d.locator("[data-dm-th=grid] td[data-i='6']").evaluate("n => n.firstChild.nodeValue") == "MSCI World")
    vis.click()
    # --- modification non enregistrée puis Fermer : trois choix
    d.locator("[data-dm-th=grid] td[data-i='1']").click()
    d.locator("[data-dm-th=bold]").click()
    d.get_by_role("button", name="Fermer", exact=True).locator("visible=true").click()
    dec = page.get_by_role("alertdialog")
    ok &= etape(page, "decision-fermeture", dec.is_visible() and [b.inner_text() for b in dec.get_by_role("button").all()] == ["Revenir à l'édition", "Abandonner", "Sauvegarder"])
    dec.get_by_role("button", name="Revenir à l'édition", exact=True).click()
    ok &= etape(page, "revenir-a-l-edition", d.is_visible())
    d.get_by_role("button", name="Fermer", exact=True).locator("visible=true").click()
    page.get_by_role("alertdialog").get_by_role("button", name="Sauvegarder", exact=True).click()
    expect(d).to_have_count(0)
    ct = [t for t in catalogue()["themes"] if t["name"] == "Recette tableau"]
    ok &= etape(page, "sauvegarde-puis-fermeture", ct[0]["cells"][1].get("bold") is True)
    # --- F5, réouverture depuis le TABLEAU (Accueil > Thèmes), rechargement des thèmes
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{tableau}']")
    page.locator(f".dm-workspace-slide [data-dm-element-id='{tableau}'] table tbody tr:nth-child(1) td:nth-child(1)").click()
    page.locator(".dm-workspace-ribbon").get_by_role("tab", name="Accueil", exact=True).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Thèmes", exact=True).click()
    page.get_by_role("menuitem", name="Thèmes personnalisés…", exact=True).click()
    d = page.locator(DLG)
    expect(d.locator("[data-dm-th=grid]")).to_be_visible()
    d.locator('[data-dm-th=lib-item][title="Recette tableau"]').click()
    poids = d.locator("[data-dm-th=grid] td").evaluate_all("l => l.slice(0, 2).map(n => getComputedStyle(n).fontWeight)")
    ok &= etape(page, "apres-F5-tableau-recharge", poids == ["700", "700"])
    d.locator("[data-dm-th=tab-chart]").click()
    d.locator('[data-dm-th=lib-item][title="Recette graphique"]').click()
    fills = sorted({n.get_attribute("fill") for n in d.locator(".dm-theme-charts__stage svg [data-chart-part=series][data-chart-key=s1]").all() if n.get_attribute("fill")})
    ok &= etape(page, "apres-F5-graphique-recharge", "#C00000" in [f.upper() for f in fills])
    # --- suppression confirmée (annulation puis confirmation)
    d.locator("[data-dm-th=lib-remove]").click()
    ok &= etape(page, "confirmation-suppression", "Recette graphique" in page.get_by_role("alertdialog").text_content())
    page.get_by_role("alertdialog").get_by_role("button", name="Annuler", exact=True).click()
    ok &= etape(page, "suppression-annulee", any(t["name"] == "Recette graphique" for t in catalogue()["chartThemes"]))
    d.locator("[data-dm-th=lib-remove]").click()
    page.get_by_role("alertdialog").get_by_role("button", name="Supprimer le thème", exact=True).click()
    expect(d.locator("p[role=status]").last).to_contain_text("supprimé")
    cat = catalogue()
    ok &= etape(page, "suppression-confirmee", not any(t["name"] == "Recette graphique" for t in cat["chartThemes"]) and any(t["name"] == "Recette tableau" for t in cat["themes"]))
    # --- mode sombre (bouton « Mode sombre » de TRAME, data-theme="dark") : deux onglets et décision ; puis petite fenêtre
    d.get_by_role("button", name="Fermer", exact=True).locator("visible=true").click()
    expect(d).to_have_count(0)
    sombre = page.get_by_role("button", name="Mode sombre", exact=True)
    sombre.click()
    ouvrir_tableau = lambda: (page.locator(".dm-workspace-ribbon").get_by_role("tab", name="Accueil", exact=True).click(),
                              page.locator(".dm-workspace-ribbon").get_by_role("button", name="Thèmes", exact=True).click(),
                              page.get_by_role("menuitem", name="Thèmes personnalisés…", exact=True).click())
    page.locator(f".dm-workspace-slide [data-dm-element-id='{tableau}'] table tbody tr:nth-child(1) td:nth-child(1)").click()
    ouvrir_tableau()
    expect(d.locator("[data-dm-th=grid]")).to_be_visible()
    ok &= etape(page, "mode-sombre-tableaux", page.evaluate("document.documentElement.getAttribute('data-theme')") == "dark")
    d.locator("[data-dm-th=tab-chart]").click()
    ok &= etape(page, "mode-sombre-graphiques", d.locator(".dm-theme-charts").is_visible())
    d.get_by_label("Nom du thème graphique").fill("Brouillon sombre")
    d.get_by_role("button", name="Fermer", exact=True).locator("visible=true").click()
    ok &= etape(page, "mode-sombre-decision", page.get_by_role("alertdialog").is_visible())
    page.get_by_role("alertdialog").get_by_role("button", name="Abandonner", exact=True).click()
    expect(d).to_have_count(0)
    sombre.click()
    ok &= etape(page, "retour-mode-clair", page.evaluate("document.documentElement.getAttribute('data-theme')") != "dark")
    page.set_viewport_size({"width": 900, "height": 620})
    page.locator(f".dm-workspace-slide [data-dm-element-id='{tableau}'] table tbody tr:nth-child(1) td:nth-child(1)").click()
    ouvrir_tableau()
    expect(d.locator("[data-dm-th=grid]")).to_be_visible()
    b = d.get_by_role("button", name="Sauvegarder le thème").locator("visible=true").bounding_box()
    ok &= etape(page, "petite-fenetre-boutons-visibles-tableaux", b is not None and b["y"] + b["height"] <= 620)
    d.locator("[data-dm-th=tab-chart]").click()
    b = d.get_by_role("button", name="Sauvegarder le thème").locator("visible=true").bounding_box()
    ok &= etape(page, "petite-fenetre-boutons-visibles-graphiques", b is not None and b["y"] + b["height"] <= 620)
    d.get_by_role("button", name="Fermer", exact=True).locator("visible=true").click()
    expect(d).to_have_count(0)
    # --- présentation réelle strictement inchangée (modèle complet, révision comprise)
    ok &= etape(page, "workspace-final-inchange", json.dumps(modele(), sort_keys=True) == avant)
    ok &= not erreurs
    journal.append({"erreurs_javascript": erreurs, "instance": adresse, "resultat": "PASS" if ok else "ECHEC"})
    (SORTIE / "recette_journal.json").write_text(json.dumps(journal, ensure_ascii=False, indent=1), encoding="utf-8")
    nav.close()
    code = 0 if ok else 1
serveur.should_exit = True
faux.shutdown()
print("RESULTAT :", "PASS" if code == 0 else "ECHEC", flush=True)
sys.exit(code)
