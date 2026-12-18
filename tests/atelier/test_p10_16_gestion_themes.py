"""P10-16 — gestion, sauvegarde et visualisation des thèmes, dans la VRAIE application TRAME (serveur isolé, ruban, menus et boutons réels) :
boutons « Sauvegarder le thème » / « Fermer » toujours accessibles, modifications non enregistrées (Sauvegarder / Abandonner / Revenir à l'édition),
changement de modèle protégé, suppression confirmée, bouton « Visualiser » (Tableaux et Graphiques), cycle complet avec F5, présentation réelle inchangée.
Données et thèmes synthétiques."""
import copy
import json

from playwright.sync_api import expect

from test_p10_15_themes_graphiques import DLG, attrs_series, catalogue, champ, ouvrir, type_, journal  # noqa: F401
from test_p10_15_micropatch_d1_d4 import themes_catalogue, recharger, choisir, TYPES  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_personnalisation import atelier, noeud  # noqa: F401
from test_p6_batch02_textes import capture

TAB = {"id": "tab-a", "name": "Tableau A", "zebra": False, "headerBackground": "#DDEEFF", "headerColor": "#028282", "bodyBackground": "#DDEEFF",
       "bodyBandBackground": "#DDEEFF", "bodyColor": "#028282"}
TAB_B = dict(TAB, id="tab-b", name="Tableau B")
GR = {"id": "gr-a", "name": "Graphique A", "style": {"palette": ["#112233", "#445566"], "titleStyle": {"fontSizePt": 18}}}
GR_B = {"id": "gr-b", "name": "Graphique B", "style": {"palette": ["#AA0000"]}}


def th(page, k):
    return page.locator(f"{DLG} [data-dm-th='{k}']")


def decision(page):
    return page.get_by_role("alertdialog")


def bouton_decision(page, nom):
    return decision(page).get_by_role("button", name=nom, exact=True)


def sauver_graphique(page):
    return page.locator(DLG).get_by_role("button", name="Sauvegarder le thème").locator("visible=true")


def fermer(page):
    page.locator(DLG).get_by_role("button", name="Fermer", exact=True).locator("visible=true").click()


def preparer(page, ids, themes=(TAB, TAB_B), graphiques=(GR, GR_B)):
    cat = catalogue(page)
    cat["themes"], cat["chartThemes"] = [copy.deepcopy(t) for t in themes], [copy.deepcopy(t) for t in graphiques]
    rep = page.evaluate("async c => (await fetch('api/themes', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ catalog: c, base: c.revision }) })).json()", cat)
    recharger(page, ids)
    return rep


def dans_la_fenetre(page, loc):
    b, vp = loc.bounding_box(), page.viewport_size
    return b is not None and b["y"] >= 0 and b["y"] + b["height"] <= vp["height"] and b["x"] >= 0 and b["x"] + b["width"] <= vp["width"]


def instantane(page, ids):
    return page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", ids["projet"])


def test_boutons_sauvegarder_et_fermer_toujours_accessibles(atelier):  # noqa: F811
    page, ids = atelier
    page.set_viewport_size({"width": 900, "height": 620})                                    # petite fenêtre, panneaux longs
    ouvrir(page, ids)
    page.locator(DLG).locator(".dm-theme-charts__chips").get_by_role("button", name="Quadrillage", exact=True).click()   # panneau long
    for onglet in ("tab-chart", "tab-table"):
        th(page, onglet).click()
        s, f = sauver_graphique(page), page.locator(DLG).get_by_role("button", name="Fermer", exact=True).locator("visible=true")
        expect(s).to_have_count(1)
        assert dans_la_fenetre(page, s) and dans_la_fenetre(page, f), onglet                 # sans défilement
        assert "dm-ui-btn--primary" in s.get_attribute("class")                              # bouton principal (indigo TRAME)
        capture(page, f"p10-16-boutons-{onglet}")


def test_fermeture_sans_modification_puis_avec_trois_choix(atelier):  # noqa: F811
    page, ids = atelier
    preparer(page, ids)
    avant = catalogue(page)
    d = ouvrir(page, ids)
    fermer(page)                                                                             # aucune modification : pas de question
    expect(page.locator(DLG)).to_have_count(0)
    d = ouvrir(page, ids)
    choisir(page, "gr-a")
    d.get_by_label("Nom du thème graphique").fill("Graphique A modifié")
    fermer(page)
    expect(decision(page)).to_be_visible()
    assert [b.inner_text() for b in decision(page).get_by_role("button").all()] == ["Revenir à l'édition", "Abandonner", "Sauvegarder"]
    capture(page, "p10-16-decision-fermeture")
    bouton_decision(page, "Revenir à l'édition").click()                                    # reste dans l'éditeur, brouillon intact
    expect(decision(page)).to_have_count(0)
    assert d.get_by_label("Nom du thème graphique").input_value() == "Graphique A modifié" and catalogue(page) == avant
    fermer(page)
    bouton_decision(page, "Abandonner").click()                                             # ferme, rien d'enregistré
    expect(page.locator(DLG)).to_have_count(0)
    assert catalogue(page) == avant
    d = ouvrir(page, ids)
    choisir(page, "gr-a")
    d.get_by_label("Nom du thème graphique").fill("Graphique A sauvé")
    fermer(page)
    bouton_decision(page, "Sauvegarder").click()                                            # sauvegarde PUIS ferme
    expect(page.locator(DLG)).to_have_count(0)
    c = catalogue(page)
    assert [t["name"] for t in c["chartThemes"]] == ["Graphique A sauvé", "Graphique B"] and c["chartThemes"][0]["style"] == GR["style"] and c["themes"] == avant["themes"]
    # onglet Tableaux : même protection
    d = ouvrir(page, ids)
    th(page, "tab-table").click()
    page.locator(f"{DLG} [data-dm-th=lib-item][data-id='tab-a']").click()
    page.locator(f"{DLG} [data-dm-th=grid] td[data-i='0']").click()
    th(page, "bold").click()
    fermer(page)
    expect(decision(page)).to_be_visible()
    bouton_decision(page, "Sauvegarder").click()
    expect(page.locator(DLG)).to_have_count(0)
    t = catalogue(page)["themes"][0]
    assert t["cells"][0].get("bold") is True and {k: v for k, v in t.items() if k != "cells"} == TAB


def test_changement_de_modele_protege_et_suppression_confirmee(atelier):  # noqa: F811
    page, ids = atelier
    preparer(page, ids)
    avant = catalogue(page)
    d = ouvrir(page, ids)
    choisir(page, "gr-a")
    champ(page, "Couleur de la série 1").fill("#00CC00")
    champ(page, "Couleur de la série 1").press("Enter")
    page.locator(f"{DLG} [data-dm-th=lib-item][data-id='gr-b']").click()                      # le brouillon serait remplacé
    expect(decision(page)).to_be_visible()
    bouton_decision(page, "Revenir à l'édition").click()
    assert page.locator(f"{DLG} [data-dm-th=lib-item][data-id='gr-a']").get_attribute("aria-pressed") == "true" and champ(page, "Couleur de la série 1").input_value() == "#00CC00"
    th(page, "lib-new").click()                          # « Nouveau thème »
    bouton_decision(page, "Abandonner").click()
    assert d.get_by_label("Nom du thème graphique").input_value() == "" and catalogue(page) == avant
    # suppression : confirmation nommant le thème ; annulation sans effet
    choisir(page, "gr-b")
    th(page, "lib-remove").click()
    expect(decision(page)).to_contain_text("Graphique B")
    capture(page, "p10-16-confirmation-suppression")
    bouton_decision(page, "Annuler").click()
    assert catalogue(page) == avant and page.locator(f"{DLG} [data-dm-th=lib-item][data-id='gr-b']").get_attribute("aria-pressed") == "true"
    th(page, "lib-remove").click()
    bouton_decision(page, "Supprimer le thème").click()
    expect(page.locator(f"{DLG} p[role=status]").last).to_contain_text("supprimé")
    c = catalogue(page)
    assert [t["id"] for t in c["chartThemes"]] == ["gr-a"] and c["chartThemes"][0] == GR and c["themes"] == avant["themes"]
    # Tableaux : suppression confirmée du seul thème désigné
    th(page, "tab-table").click()
    page.locator(f"{DLG} [data-dm-th=lib-item][data-id='tab-b']").click()
    th(page, "lib-remove").click()
    expect(decision(page)).to_contain_text("Tableau B")
    bouton_decision(page, "Annuler").click()
    assert catalogue(page)["themes"] == avant["themes"]
    th(page, "lib-remove").click()
    bouton_decision(page, "Supprimer le thème").click()
    expect(th(page, "status")).to_contain_text("supprimé")
    c2 = catalogue(page)
    assert c2["themes"] == [TAB] and c2["chartThemes"] == c["chartThemes"]
    journal("p10_16_suppression", {"avant": avant, "apres": c2})


def test_visualiser_tableaux_et_graphiques_on_off(atelier):  # noqa: F811
    page, ids = atelier
    preparer(page, ids)
    avant_modele = instantane(page, ids)
    d = ouvrir(page, ids)
    vis = th(page, "visualise")
    expect(vis).to_have_count(1)
    th(page, "tab-table").click()
    page.locator(f"{DLG} [data-dm-th=lib-item][data-id='tab-a']").click()
    page.locator(f"{DLG} [data-dm-th=grid] td[data-i='7']").click()
    th(page, "bold").click()                                                                  # une différence de style à préserver
    styles = lambda: page.evaluate("() => [...document.querySelectorAll('.dm-theme-dialog [data-dm-th=grid] td')].map(t => { const c = getComputedStyle(t); return [c.backgroundColor, c.color, c.fontWeight, c.textAlign, c.fontSize]; })")
    textes = lambda: page.evaluate("() => [...document.querySelectorAll('.dm-theme-dialog [data-dm-th=grid] td')].map(t => t.firstChild.nodeValue)")
    s0, sel0 = styles(), page.locator(f"{DLG} [data-dm-th=grid] td[aria-selected=true]").count()
    for _ in range(3):                                                                        # activations consécutives
        vis.click()
        assert vis.get_attribute("aria-pressed") == "true"
        t = textes()
        assert "MSCI World" in t and any("%" in x for x in t) and any(x.replace(" ", "").replace(",", "").isdigit() for x in t)   # textes, nombres, pourcentages
        assert styles() == s0 and page.locator(f"{DLG} [data-dm-th=grid] td[aria-selected=true]").count() == sel0
        capture(page, "p10-16-visualiser-tableaux-on")
        vis.click()
        assert vis.get_attribute("aria-pressed") == "false" and set(textes()) == {"Texte"} and styles() == s0
    capture(page, "p10-16-visualiser-tableaux-off")
    th(page, "tab-chart").click()
    choisir(page, "gr-a")
    couleurs = lambda: sorted({x["fill"] for x in attrs_series(page) if x["tag"] == "rect"})
    c0 = couleurs()
    vis.click()
    svg_txt = lambda: page.locator(f"{DLG} .dm-theme-charts__stage svg").text_content()
    for nom, partie in TYPES:                                                                  # six types, séries fictives réalistes
        type_(page, nom)
        assert "MSCI World" in svg_txt() and len({x["key"] for x in attrs_series(page, partie)}) == 2, nom
    capture(page, "p10-16-visualiser-graphiques-on")
    type_(page, "Colonnes")
    assert couleurs() == c0                                                                   # styles du thème inchangés
    vis.click()
    assert "MSCI World" not in svg_txt() and "Série 1" in svg_txt()
    fermer(page)                                                                               # la tableau a été modifié (gras) : décision attendue, Visualiser n'ajoute rien
    bouton_decision(page, "Abandonner").click()
    assert json.dumps(instantane(page, ids), sort_keys=True) == json.dumps(avant_modele, sort_keys=True)   # présentation réelle intacte


def test_fermeture_pendant_sauvegarde_echec_puis_reussite(atelier):  # noqa: F811
    page, ids = atelier
    preparer(page, ids)
    avant = catalogue(page)
    d = ouvrir(page, ids)
    choisir(page, "gr-a")
    d.get_by_label("Nom du thème graphique").fill("Échec contrôlé")
    page.route("**/api/themes", lambda route: route.fulfill(status=500, content_type="application/json", body='{"detail": "erreur contrôlée"}') if route.request.method == "PUT" else route.continue_())
    fermer(page)
    bouton_decision(page, "Sauvegarder").click()                                            # échec : JAMAIS affiché comme réussi, la fenêtre reste ouverte
    expect(page.locator(f"{DLG} p[role=status]").last).to_contain_text("brouillon est conservé")
    expect(page.locator(DLG)).to_have_count(1)
    assert d.get_by_label("Nom du thème graphique").input_value() == "Échec contrôlé" and catalogue(page) == avant
    page.unroute("**/api/themes")
    tenues = []
    page.route("**/api/themes", lambda route: tenues.append(route) if route.request.method == "PUT" else route.continue_())
    sauver_graphique(page).click()
    fermer(page)                                                                                # fermeture demandée PENDANT l'enregistrement : différée
    expect(page.locator(DLG)).to_have_count(1)
    tenues[0].continue_()
    expect(page.locator(DLG)).to_have_count(0)                                                  # fermée après la réussite
    assert catalogue(page)["chartThemes"][0]["name"] == "Échec contrôlé"


def test_cycle_complet_creer_sauver_f5_rouvrir_modifier(atelier):  # noqa: F811
    page, ids = atelier
    preparer(page, ids, themes=(), graphiques=())
    avant_modele = instantane(page, ids)
    d = ouvrir(page, ids)
    d.get_by_label("Nom du thème graphique").fill("Cycle graphique")
    d.locator(".dm-theme-charts__chips").get_by_role("button", name="Série 2", exact=True).click()
    champ(page, "Couleur de la série 2").fill("#123456")
    champ(page, "Couleur de la série 2").press("Enter")
    sauver_graphique(page).click()
    expect(page.locator(f"{DLG} p[role=status]").last).to_contain_text("enregistré")
    th(page, "tab-table").click()
    th(page, "name").fill("Cycle tableau")
    page.locator(f"{DLG} [data-dm-th=grid] td[data-i='3']").click()
    th(page, "bold").click()
    sauver_graphique(page).click()
    expect(th(page, "status")).to_contain_text("enregistré")
    fermer(page)
    expect(page.locator(DLG)).to_have_count(0)                                                  # tout est enregistré : pas de question
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{ids['graphe']}']")
    d = ouvrir(page, ids)
    g = next(t for t in catalogue(page)["chartThemes"] if t["name"] == "Cycle graphique")
    choisir(page, g["id"])
    d.locator(".dm-theme-charts__chips").get_by_role("button", name="Série 2", exact=True).click()
    assert champ(page, "Couleur de la série 2").input_value() == "#123456"
    d.locator(".dm-theme-charts__chips").get_by_role("button", name="Série 1", exact=True).click()
    champ(page, "Couleur de la série 1").fill("#654321")
    champ(page, "Couleur de la série 1").press("Enter")
    sauver_graphique(page).click()
    expect(page.locator(f"{DLG} p[role=status]").last).to_contain_text("enregistré")
    th(page, "tab-table").click()
    t = next(x for x in catalogue(page)["themes"] if x["name"] == "Cycle tableau")
    page.locator(f"{DLG} [data-dm-th=lib-item][data-id='{t['id']}']").click()
    assert page.locator(f"{DLG} [data-dm-th=grid] td[data-i='3']").evaluate("n => getComputedStyle(n).fontWeight") == "700"
    fermer(page)
    expect(page.locator(DLG)).to_have_count(0)
    c = catalogue(page)
    assert next(x for x in c["chartThemes"] if x["name"] == "Cycle graphique")["style"]["palette"][:2] == ["#654321", "#123456"]
    assert json.dumps(instantane(page, ids), sort_keys=True) == json.dumps(avant_modele, sort_keys=True)
    journal("p10_16_cycle_complet", c)
