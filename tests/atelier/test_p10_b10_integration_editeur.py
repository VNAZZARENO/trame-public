"""Batch 10 — éditeur commun de thèmes (Tableaux + Graphiques dans une seule fenêtre) : sauvegarde asynchrone protégée (D5), noms historiques (D7),
coexistence des deux catalogues, quadrillage / axes / espacement des colonnes / marqueurs indépendants (rendu RÉEL du moteur), intégrité de la présentation.
Vrai Workspace, vrai endpoint /api/themes ; réponses serveur retardées, refusées, invalides ou en conflit simulées par interception réseau. Données synthétiques."""
import copy
import json

from playwright.sync_api import expect

from test_p10_15_themes_graphiques import DLG, attrs_series, catalogue, champ, ouvrir, type_, journal, projet  # noqa: F401
from test_p10_15_micropatch_d1_d4 import themes_catalogue, recharger, choisir, sauver, nb, TYPES  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_personnalisation import atelier, enregistrer  # noqa: F401
from test_p6_batch02_textes import capture

GRIL_V, GRIL_C = "Quadrillage — axe des valeurs (horizontal)", "Quadrillage — axe des catégories (vertical)"
EPAIS, MARQ, ESPACE = "Épaisseur du trait (pt) — toutes les séries", "Taille des marqueurs (pt) — toutes les séries", "Espacement des colonnes (%) — toutes les colonnes"
THEME_TAB = {"id": "tab-hist", "name": "  Tableau historique  ", "zebra": False, "headerBackground": "#DDEEFF", "headerColor": "#028282", "bodyBackground": "#DDEEFF",
             "bodyBandBackground": "#DDEEFF", "bodyColor": "#028282"}


def th(page, k):
    return page.locator(f"{DLG} [data-dm-th='{k}']")


def statut(page):
    return page.locator(f"{DLG} p[role=status]").last


def sauver_bouton(page):
    return page.locator(DLG).locator(".dm-theme-charts__foot").get_by_role("button", name="Sauvegarder le thème")


def retenir(page, methode="PUT"):
    """Intercepte les écritures du catalogue : elles sont CONSERVÉES (réponse retardée) jusqu'à release()."""
    tenues = []
    page.route("**/api/themes", lambda route: tenues.append(route) if route.request.method == methode else route.continue_())
    return tenues


def test_d5_reponse_retardee_champs_verrouilles_puis_succes(atelier):  # noqa: F811
    page, ids = atelier
    themes_catalogue(page, [{"id": "h1", "name": "Historique", "style": {"palette": ["#112233", "#445566"]}}])
    recharger(page, ids)
    d = ouvrir(page, ids)
    choisir(page, "h1")
    tenues = retenir(page)
    nom = d.get_by_label("Nom du thème graphique")
    nom.fill("First")
    sauver_bouton(page).click()
    expect(nom).to_be_disabled()                                                              # nom verrouillé
    expect(sauver_bouton(page)).to_be_disabled()                                              # pas de double sauvegarde
    sauver_bouton(page).click(force=True)
    assert page.evaluate("() => [...document.querySelectorAll('.dm-theme-dialog .dm-theme-charts > *')].filter(n => n.hasAttribute('inert')).length") >= 3   # palettes, composants, thème : inertes
    expect(th(page, "tab-table")).to_be_disabled()                                           # changement d'onglet refusé pendant l'enregistrement
    d.get_by_label("Thème graphique enregistré").evaluate("n => { n.value = ''; n.dispatchEvent(new Event('change')); }")   # tentative contournant l'interface : ignorée
    assert nom.input_value() == "First"
    assert len(tenues) == 1                                                                   # une seule requête
    tenues[0].continue_()
    expect(statut(page)).to_contain_text("enregistré")
    rec = catalogue(page)["chartThemes"][0]
    assert rec["name"] == "First" and rec["style"]["palette"] == ["#112233", "#445566"]
    expect(nom).to_be_enabled()
    assert nom.input_value() == "First"                                                       # brouillon resynchronisé sur le catalogue retourné
    journal("p10_b10_d5_reponse_retardee", rec)


def test_d5_erreur_500_reponse_invalide_conflit_et_nouvelle_tentative(atelier):  # noqa: F811
    page, ids = atelier
    themes_catalogue(page, [{"id": "h1", "name": "Historique", "style": {"palette": ["#112233"]}}])
    recharger(page, ids)
    d = ouvrir(page, ids)
    choisir(page, "h1")
    nom = d.get_by_label("Nom du thème graphique")
    avant = catalogue(page)
    # (a) HTTP 500 contrôlé : brouillon conservé
    page.route("**/api/themes", lambda route: route.fulfill(status=500, content_type="application/json", body='{"detail": "Erreur contrôlée"}') if route.request.method == "PUT" else route.continue_())
    nom.fill("Second")
    d.get_by_role("button", name="+ Couleur").click()
    sauver_bouton(page).click()
    expect(statut(page)).to_contain_text("brouillon est conservé")
    assert nom.input_value() == "Second" and nb(page, "series") == 2 and catalogue(page) == avant       # brouillon intact, serveur intact
    # (b) réponse 200 invalide : refusée, brouillon conservé
    page.unroute("**/api/themes")
    page.route("**/api/themes", lambda route: route.fulfill(status=200, content_type="application/json", body='{"revision": -5}') if route.request.method == "PUT" else route.continue_())
    sauver_bouton(page).click()
    expect(statut(page)).to_contain_text("invalide")
    assert nom.input_value() == "Second" and nb(page, "series") == 2 and catalogue(page) == avant
    page.unroute("**/api/themes")
    # (c) conflit de révision RÉEL : un autre utilisateur modifie le catalogue entre-temps
    autre = copy.deepcopy(catalogue(page))
    autre["chartThemes"].append({"id": "autre", "name": "Autre auteur", "style": {}})
    assert page.request.put(page.url.split("/projets/")[0] + "/api/themes", data={"catalog": autre, "base": autre["revision"]}).ok
    sauver_bouton(page).click()
    expect(statut(page)).to_contain_text("brouillon est conservé")
    assert nom.input_value() == "Second" and nb(page, "series") == 2
    page.wait_for_timeout(700)                                                                # relecture silencieuse du catalogue (révision à jour)
    # (d) nouvelle tentative : réussit, sans perdre la modification de l'autre auteur
    sauver_bouton(page).click()
    expect(statut(page)).to_contain_text("Thème enregistré")
    c = catalogue(page)
    assert [t["id"] for t in c["chartThemes"]] == ["h1", "autre"]
    h1 = c["chartThemes"][0]
    assert h1["name"] == "Second" and len(h1["style"]["palette"]) == 2
    journal("p10_b10_d5_erreurs_conflit_retentative", {"catalogue_final": c})


def test_d5_fermeture_et_onglet_pendant_enregistrement(atelier):  # noqa: F811
    page, ids = atelier
    themes_catalogue(page, [{"id": "h1", "name": "Historique", "style": {"palette": ["#112233"]}}])
    recharger(page, ids)
    d = ouvrir(page, ids)
    choisir(page, "h1")
    tenues = retenir(page)
    d.get_by_label("Nom du thème graphique").fill("Fermé pendant")
    sauver_bouton(page).click()
    expect(th(page, "tab-chart")).to_be_disabled()
    page.keyboard.press("Escape")                                                             # fermeture demandée pendant l'enregistrement
    expect(page.locator(DLG)).to_have_count(1)                                                # P10-16 : fermeture DIFFÉRÉE (jamais de perte silencieuse si l'enregistrement échoue)
    tenues[0].continue_()
    expect(page.locator(DLG)).to_have_count(0)                                                # fermée après la réussite ; aucune erreur JavaScript (fixture)
    assert catalogue(page)["chartThemes"][0]["name"] == "Fermé pendant"


def test_deux_catalogues_coexistent_et_noms_historiques_intacts(atelier):  # noqa: F811
    page, ids = atelier
    cat = catalogue(page)
    cat["themes"] = [copy.deepcopy(THEME_TAB)]
    cat["chartThemes"] = [{"id": "g-hist", "name": "  Graphique historique  ", "style": {"titleStyle": {"fontSizePt": 18}}}]
    rep = page.evaluate("async c => (await fetch('api/themes', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ catalog: c, base: c.revision }) })).json()", cat)
    ref = {"themes": copy.deepcopy(rep["themes"]), "chartThemes": copy.deepcopy(rep["chartThemes"]), "revision": rep["revision"]}
    recharger(page, ids)
    d = ouvrir(page, ids)
    choisir(page, "g-hist")
    sauver(page)                                                                              # D7 : nom historique (espaces) non modifié = identique
    c = catalogue(page)
    assert c["chartThemes"] == ref["chartThemes"] and c["themes"] == ref["themes"] and c["revision"] == ref["revision"]
    th(page, "tab-table").click()
    page.locator(f"{DLG} [data-dm-th=lib-item][data-id='tab-hist']").click()   # P10-16 : panneau Mes thèmes
    th(page, "save").click()
    expect(th(page, "status")).to_contain_text("enregistré")
    c = catalogue(page)
    assert c["themes"] == ref["themes"] and c["chartThemes"] == ref["chartThemes"]             # thème de tableau intact aussi
    # modification réelle d'un thème de tableau : thèmes graphiques strictement identiques
    page.locator(f"{DLG} [data-dm-th=grid] td[data-i='0']").click()
    th(page, "bold").click()
    th(page, "save").click()
    expect(th(page, "status")).to_contain_text("enregistré")
    c = catalogue(page)
    assert c["chartThemes"] == ref["chartThemes"] and c["themes"][0]["name"] == "  Tableau historique  " and "cells" in c["themes"][0]
    assert {k: v for k, v in c["themes"][0].items() if k != "cells"} == THEME_TAB                # propriétés historiques conservées
    # modification d'un thème graphique : thèmes de tableaux identiques
    th(page, "tab-chart").click()
    champ(page, "Couleur de la série 1").fill("#CC0000")
    champ(page, "Couleur de la série 1").press("Enter")
    sauver(page)
    c2 = catalogue(page)
    assert c2["themes"] == c["themes"] and c2["chartThemes"][0]["name"] == "  Graphique historique  "
    assert c2["chartThemes"][0]["style"]["titleStyle"] == {"fontSizePt": 18} and c2["chartThemes"][0]["style"]["palette"][0] == "#CC0000"
    journal("p10_b10_deux_catalogues", {"reference": ref, "apres_tableau": c, "apres_graphique": c2})


def test_editeur_commun_une_fenetre_deux_onglets_captures(atelier):  # noqa: F811
    page, ids = atelier
    d = ouvrir(page, ids)
    assert page.locator(DLG).count() == 1 and page.locator(".dm-theme-dialog").count() == 1                 # une seule fenêtre
    assert [b.inner_text() for b in d.locator(".dm-themeedit__tab").all()] == ["Tableaux", "Graphiques"]
    capture(page, "b10-editeur-graphiques-clair")
    page.emulate_media(color_scheme="dark")
    capture(page, "b10-editeur-graphiques-sombre")
    page.emulate_media(color_scheme="light")
    th(page, "tab-table").click()
    expect(th(page, "grid")).to_be_visible()
    capture(page, "b10-editeur-tableaux")
    th(page, "tab-chart").click()
    for nom, partie in TYPES:                                                                 # six types : aperçu réel
        type_(page, nom)
        assert nb(page, partie) == 3, nom
        capture(page, f"b10-type-{nom.lower()}")
    page.set_viewport_size({"width": 760, "height": 600})
    b = page.locator(DLG).bounding_box()
    assert b["x"] >= 0 and b["x"] + b["width"] <= 760
    capture(page, "b10-editeur-fenetre-reduite")
    th(page, "tab-table").click()
    assert th(page, "grid").is_visible()


def etiquettes(page):
    return page.evaluate("""() => [...document.querySelectorAll('.dm-theme-dialog .dm-theme-charts__stage svg .dm-workspace-chart__label text, .dm-theme-dialog .dm-theme-charts__stage svg text.dm-workspace-chart__label')].map(t => t.textContent)""")


def test_quadrillage_deux_directions_independantes(atelier):  # noqa: F811
    page, ids = atelier
    d = ouvrir(page, ids)
    type_(page, "Colonnes")
    d.locator(".dm-theme-charts__chips").get_by_role("button", name="Quadrillage", exact=True).click()
    avant = etiquettes(page)
    for lab, val in (("Couleur — " + GRIL_V, "#AA0000"), ("Couleur — " + GRIL_C, "#0000AA")):
        champ(page, lab).fill(val)
        champ(page, lab).press("Enter")
    champ(page, "Épaisseur (pt) — " + GRIL_V).fill("2")
    champ(page, "Épaisseur (pt) — " + GRIL_V).press("Enter")
    champ(page, "Épaisseur (pt) — " + GRIL_C).fill("1")
    champ(page, "Épaisseur (pt) — " + GRIL_C).press("Enter")
    champ(page, "Style — " + GRIL_V).select_option("dash")
    champ(page, "Style — " + GRIL_C).select_option("dot")
    champ(page, "Intensité — " + GRIL_V).select_option("light")
    lignes = lambda role: page.evaluate("""r => [...document.querySelectorAll('.dm-theme-dialog .dm-theme-charts__stage svg [data-dm-grid="' + r + '"]')].map(n => n.getAttribute('style'))""", role)
    v, c = lignes("value"), lignes("category")
    assert v and all("stroke:#AA0000" in x and "stroke-width:2" in x and "stroke-dasharray" in x and "stroke-opacity:0.35" in x for x in v), v          # horizontal
    assert c and all("stroke:#0000AA" in x and "stroke-dasharray:1 1" in x and "opacity" not in x for x in c), c                                          # vertical, indépendant
    assert etiquettes(page) == avant                                                          # aucune graduation ni limite modifiée
    capture(page, "b10-quadrillage-independant")
    for nom in ("Courbes", "Aires", "Colonnes"):
        type_(page, nom)
        assert lignes("value") and "stroke:#AA0000" in lignes("value")[0]
    d.get_by_label("Nom du thème graphique").fill("Grille B10")
    sauver(page)
    st = next(t for t in catalogue(page)["chartThemes"] if t["name"] == "Grille B10")["style"]
    assert st["gridlines"] == {"value": {"color": "#AA0000", "widthPt": 2, "dash": "dash", "intensity": "light"},
                               "category": {"show": True, "color": "#0000AA", "widthPt": 1, "dash": "dot"}}, st          # ni every ni minor ; show vertical matérialisé par l'édition
    recharger(page, ids)
    d = ouvrir(page, ids)
    choisir(page, next(t for t in catalogue(page)["chartThemes"] if t["name"] == "Grille B10")["id"])
    d.locator(".dm-theme-charts__chips").get_by_role("button", name="Quadrillage", exact=True).click()
    assert champ(page, "Couleur — " + GRIL_C).input_value() == "#0000AA" and champ(page, "Style — " + GRIL_V).input_value() == "dash"
    journal("p10_b10_quadrillage", st)


def test_axes_police_taille_couleur_independants(atelier):  # noqa: F811
    page, ids = atelier
    d = ouvrir(page, ids)
    type_(page, "Colonnes")
    avant = etiquettes(page)
    d.locator(".dm-theme-charts__chips").get_by_role("button", name="Axes", exact=True).click()
    AX, AY = "Axe X (catégories / abscisses)", "Axe Y (valeurs)"
    champ(page, "Police — " + AX).select_option("Arial")
    champ(page, "Taille (pt) — " + AX).fill("14")
    champ(page, "Taille (pt) — " + AX).press("Enter")
    champ(page, "Couleur du texte — " + AX).fill("#AA0000")
    champ(page, "Couleur du texte — " + AX).press("Enter")
    champ(page, "Gras — " + AX).check()
    champ(page, "Police — " + AY).select_option("Verdana")
    champ(page, "Taille (pt) — " + AY).fill("8")
    champ(page, "Taille (pt) — " + AY).press("Enter")
    champ(page, "Couleur du texte — " + AY).fill("#0000CC")
    champ(page, "Couleur du texte — " + AY).press("Enter")
    mesure = lambda: page.evaluate("""() => { const s = '.dm-theme-dialog .dm-theme-charts__stage svg ';
      const y = [...document.querySelectorAll(s + 'text.dm-workspace-chart__label[text-anchor=end]')].filter(t => !t.classList.contains('dm-workspace-chart__label--y2'));
      const x = [...document.querySelectorAll(s + 'g.dm-workspace-chart__label[text-anchor=middle] > text')];
      const f = t => { const c = getComputedStyle(t); return { size: c.fontSize, family: c.fontFamily, fill: c.fill, weight: c.fontWeight }; };
      return { y: y.map(f), x: x.map(f) }; }""")
    m = mesure()
    assert m["y"] and m["x"]
    assert all(e["size"] == "8px" and "Verdana" in e["family"] and e["fill"] == "rgb(0, 0, 204)" for e in m["y"]), m["y"]                      # axe Y
    assert all(e["size"] == "14px" and "Arial" in e["family"] and e["fill"] == "rgb(170, 0, 0)" and int(e["weight"]) >= 700 for e in m["x"]), m["x"]   # axe X, indépendant
    assert etiquettes(page) == avant                                                          # mêmes graduations et libellés : aucune limite ni format touché
    capture(page, "b10-axes-xy")
    for nom in ("Courbes", "Nuage", "Aires"):
        type_(page, nom)
        assert mesure()["y"], nom
    type_(page, "Secteurs")
    assert d.locator(".dm-theme-charts__chips").get_by_role("button", name="Axes", exact=True).count() == 0     # sans objet : absent
    type_(page, "Colonnes")
    d.get_by_label("Nom du thème graphique").fill("Axes B10")
    sauver(page)
    st = next(t for t in catalogue(page)["chartThemes"] if t["name"] == "Axes B10")["style"]
    assert st["axisX"] == {"labelStyle": {"fontFamily": "Arial", "fontSizePt": 14, "color": "#AA0000", "bold": True}}
    assert st["axisY"] == {"labelStyle": {"fontFamily": "Verdana", "fontSizePt": 8, "color": "#0000CC"}}
    assert "min" not in st["axisY"] and "ticks" not in st["axisX"]
    journal("p10_b10_axes", st)


def largeurs(page, cle="s1"):
    return page.evaluate("""k => [...document.querySelectorAll('.dm-theme-dialog .dm-theme-charts__stage svg rect[data-chart-part="series"][data-chart-key="' + k + '"]')].map(n => parseFloat(n.getAttribute('width')))""", cle)


def test_espacement_des_colonnes(atelier):  # noqa: F811
    page, ids = atelier
    d = ouvrir(page, ids)
    chip = lambda n: d.locator(".dm-theme-charts__chips").get_by_role("button", name=n, exact=True).click()
    type_(page, "Colonnes")
    chip("Série 1")
    historique = largeurs(page)
    res = {}
    for gap in (0, 100, 300):
        champ(page, ESPACE).fill(str(gap))
        champ(page, ESPACE).press("Enter")
        res[gap] = largeurs(page)[0]
    assert res[0] > res[100] > res[300]                                                       # la largeur des colonnes évolue réellement
    assert 1.8 < res[0] / res[300] < 2.2 and 1.2 < res[0] / res[100] < 1.5                    # n = 3 séries : (3 + g/100) colonnes par catégorie
    capture(page, "b10-espacement-300")
    d.get_by_role("button", name="Espacement automatique").click()
    assert largeurs(page) == historique                                                       # propriété retirée : rendu historique exact
    type_(page, "Combiné")
    chip("Série 1")
    assert d.get_by_label(ESPACE, exact=True).count() == 1                                    # séries en colonnes
    chip("Série 2")
    assert d.get_by_label(ESPACE, exact=True).count() == 0                                    # série en ligne
    for nom in ("Courbes", "Aires", "Nuage"):
        type_(page, nom)
        chip("Série 1")
        assert d.get_by_label(ESPACE, exact=True).count() == 0, nom
    type_(page, "Secteurs")
    chip("Part 1")
    assert d.get_by_label(ESPACE, exact=True).count() == 0
    type_(page, "Colonnes")
    chip("Série 1")
    champ(page, ESPACE).fill("120")
    champ(page, ESPACE).press("Enter")
    d.get_by_label("Nom du thème graphique").fill("Colonnes B10")
    sauver(page)
    assert next(t for t in catalogue(page)["chartThemes"] if t["name"] == "Colonnes B10")["style"]["gapWidthPct"] == 120
    journal("p10_b10_espacement", {"largeur_s1": res, "historique": historique})


def test_marqueurs_independants_du_trait(atelier):  # noqa: F811
    page, ids = atelier
    d = ouvrir(page, ids)
    chip = lambda n: d.locator(".dm-theme-charts__chips").get_by_role("button", name=n, exact=True).click()
    rayons = lambda: sorted({x["r"] for x in attrs_series(page) if x["tag"] == "circle"})
    traits = lambda: sorted({x["sw"] for x in attrs_series(page) if x["tag"] == "path" and x["fill"] == "none"})
    type_(page, "Courbes")
    chip("Série 1")
    champ(page, EPAIS).fill("6")
    champ(page, EPAIS).press("Enter")
    historique = rayons()                                                                     # sans taille : rayon dérivé de l'épaisseur (7.8)
    champ(page, MARQ).fill("12")
    champ(page, MARQ).press("Enter")
    assert rayons() == ["6"] and traits() == ["6"]                                            # marqueurs 12 pt, trait 6 pt
    champ(page, EPAIS).fill("2")
    champ(page, EPAIS).press("Enter")
    assert rayons() == ["6"] and traits() == ["2"]                                            # trait modifié, marqueurs constants
    champ(page, MARQ).fill("4")
    champ(page, MARQ).press("Enter")
    assert rayons() == ["2"] and traits() == ["2"]                                            # marqueurs modifiés, trait constant
    capture(page, "b10-marqueurs-independants")
    champ(page, "Marqueurs — toutes les séries").uncheck()
    assert rayons() == [] and d.get_by_label(MARQ, exact=True).count() == 0                  # marqueurs masqués : aucun contrôle sans effet
    champ(page, "Marqueurs — toutes les séries").check()
    assert rayons() == ["2"]
    type_(page, "Combiné")
    chip("Série 2")
    assert d.get_by_label(MARQ, exact=True).count() == 1 and rayons() == ["2"]                # séries en ligne du combiné
    chip("Série 1")
    assert d.get_by_label(MARQ, exact=True).count() == 0
    type_(page, "Nuage")
    chip("Série 1")
    assert d.get_by_label(MARQ, exact=True).count() == 1
    type_(page, "Courbes")
    d.get_by_label("Nom du thème graphique").fill("Marqueurs B10")
    sauver(page)
    st = next(t for t in catalogue(page)["chartThemes"] if t["name"] == "Marqueurs B10")["style"]
    assert st["markerSizePt"] == 4 and st["lineWidthPt"] == 2
    journal("p10_b10_marqueurs", {"historique": historique, "style": st})


def instantane(page, ids):
    return page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", ids["projet"])


def test_integrite_financiere_parcours_complet_deux_onglets(atelier):  # noqa: F811
    """Présentation commune : tableau à formules (une formule référencée par une autre), graphique à dates irrégulières, limites, devise, marges, légende, liaison
    synthétique, styles manuels. Parcours : onglet Graphiques (sauvegarde refusée puis réussie), onglet Tableaux, retour, fermeture, rechargement.
    Le modèle complet (révision comprise) reste strictement identique ; aucune requête de projet ni de DataLoader."""
    from test_calc_mode import calc
    from test_calc_valeur import saisir, td
    page, ids = atelier
    page.evaluate("""async ([id, eid]) => {
      const p = await (await fetch('api/projets/' + id)).json(), e = p.slides.flatMap(s => s.elements).find(x => x.elementId === eid);
      const off = [0, 19, 26, 70, 71, 150, 155, 200, 230, 300], d0 = Date.UTC(2026, 0, 5);
      e.content.xKind = 'date';
      e.content.series.forEach(s => s.cachedPoints.forEach((q, k) => { q.x = new Date(d0 + off[k % off.length] * 86400000).toISOString().slice(0, 10); }));
      e.style.axisX = { show: true, title: null, min: '2026-01-01', max: '2026-12-31', timeScale: 'time' };
      e.style.axisY = Object.assign({}, e.style.axisY, { min: 0, max: 200, format: { kind: 'currency', decimals: 2, currency: 'EUR' } });
      e.style.chartMargins = { mode: 'custom', top: 6, right: 20, bottom: 10, left: 8 };
      e.style.title = 'Titre perso'; e.style.showTitle = true; e.style.showLegend = true; e.style.legendPosition = 'right';
      e.style.dataLabels = { show: true, position: 'auto', content: 'value', format: { kind: 'percent', decimals: 1, currency: null } };
      e.style.seriesStyles.s2 = Object.assign({}, e.style.seriesStyles.s2, { color: '#1BAF7A', lineWidthPt: 5 });
      const r = await fetch('api/projets/' + id, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ projet: p, auteur: 'Test', base: p.trame.revision }) });
      if (!r.ok) throw Error(await r.text()); }""", [ids["projet"], ids["graphe"]])
    recharger(page, ids)
    calc(page, True)
    saisir(page, 1, 1, "12.5")
    saisir(page, 2, 1, "7.5")
    td(page, 2, 2).click()
    page.keyboard.press("=")
    td(page, 1, 1).click()
    page.keyboard.type("+")
    td(page, 2, 1).click()
    page.keyboard.press("Enter")
    expect(td(page, 2, 2)).to_have_text("20")
    td(page, 1, 2).click()                                                                    # formule référencée par une autre : =B2*2
    page.keyboard.press("=")
    td(page, 2, 2).click()
    page.keyboard.type("*2")
    page.keyboard.press("Enter")
    expect(td(page, 1, 2)).to_have_text("40")
    enregistrer(page)
    requetes = []
    page.on("request", lambda r: requetes.append((r.method, r.url)))
    avant = instantane(page, ids)
    t = next(e for e in avant["slides"][0]["elements"] if e["kind"] == "table")
    cles = [c["columnKey"] for c in t["content"]["columns"]]
    assert t["content"]["rows"][1]["cells"][cles[1]]["formula"]["expr"] == "=A1+A2" and t["content"]["rows"][0]["cells"][cles[1]]["formula"]["expr"] == "=B2*2"
    assert t["content"]["rows"][0]["cells"][cles[1]]["value"] == 40
    cat0 = catalogue(page)
    d = ouvrir(page, ids)
    # onglet Graphiques : modification, sauvegarde REFUSÉE puis réussie
    champ(page, "Couleur de la série 1").fill("#CC0000")
    champ(page, "Couleur de la série 1").press("Enter")
    d.get_by_role("button", name="+ Couleur").click()
    d.get_by_label("Nom du thème graphique").fill("Thème commun")
    page.route("**/api/themes", lambda route: route.fulfill(status=500, content_type="application/json", body='{"detail": "refus contrôlé"}') if route.request.method == "PUT" else route.continue_())
    sauver_bouton(page).click()
    expect(statut(page)).to_contain_text("brouillon est conservé")
    assert catalogue(page) == cat0
    page.unroute("**/api/themes")
    sauver_bouton(page).click()
    expect(statut(page)).to_contain_text("Thème enregistré")
    # onglet Tableaux : nouveau thème, cellule en gras, sauvegarde
    th(page, "tab-table").click()
    th(page, "name").fill("Tableau commun")
    page.locator(f"{DLG} [data-dm-th=grid] td[data-i='0']").click()
    th(page, "bold").click()
    th(page, "save").click()
    expect(th(page, "status")).to_contain_text("enregistré")
    th(page, "tab-chart").click()                                                             # retour : le brouillon graphique est resynchronisé, rien n'est perdu
    assert d.get_by_label("Nom du thème graphique").input_value() == "Thème commun"
    c = catalogue(page)
    g0, t0 = cat0.get("chartThemes", []), cat0.get("themes", [])   # serveur neuf : chartThemes absent du catalogue initial (facultatif) -> liste vide
    assert c["chartThemes"][:len(g0)] == g0 and [t["name"] for t in c["chartThemes"][len(g0):]] == ["Thème commun"]   # les autres entrées sont strictement identiques
    assert c["themes"][:len(t0)] == t0 and [t["name"] for t in c["themes"][len(t0):]] == ["Tableau commun"]
    page.keyboard.press("Escape")
    assert json.dumps(instantane(page, ids), sort_keys=True) == json.dumps(avant, sort_keys=True)          # modèle complet, révision incluse
    assert not [r for r in requetes if r[0] in ("PUT", "POST") and "/api/projets/" in r[1]]                 # aucune écriture du projet
    assert not [r for r in requetes if "dataloader" in r[1].lower() or "/api/sources" in r[1].lower()]      # aucune requête DataLoader
    recharger(page, ids)
    apres = instantane(page, ids)
    assert json.dumps(apres, sort_keys=True) == json.dumps(avant, sort_keys=True)
    page.keyboard.press("Control+z")                                                          # Undo / Redo non affectés
    assert json.dumps(instantane(page, ids), sort_keys=True) == json.dumps(avant, sort_keys=True)
    journal("p10_b10_modele_avant", avant)
    journal("p10_b10_modele_apres", apres)
    journal("p10_b10_catalogue_final", c)


RENDU = """() => {
  const size = DeckMaker.workspace.render.slideSize(), U = DeckMaker.utils;
  const MARGES = { mode: 'custom', top: 4, right: 30, bottom: 12, left: 8 };
  const GRILLE = { value: { color: '#112233', widthPt: 2, dash: 'dash', intensity: 'full' }, category: { show: true, color: '#445566', widthPt: 1, dash: 'dot', intensity: 'light' } };
  const dates = ['2026-01-05', '2026-02-20', '2026-03-02', '2026-06-15', '2026-07-01'], cats = ['T1', 'T2', 'T3', 'T4', 'T5'], vals = [[10, 40, 25, 60, 45], [20, 15, 50, 35, 70]];
  const el = (type, patch, xKind, noms) => {
    const st = Object.assign({ title: 'T', showTitle: true, showLegend: true, legendPosition: 'bottom', showGridlines: true,
      axisX: { show: true, title: null, format: { kind: 'text', decimals: 0, currency: null } }, axisY: { show: true, title: null, format: { kind: 'number', decimals: 0, currency: null } }, seriesStyles: {} }, patch.style || {});
    const series = [0, 1].map(i => ({ seriesKey: 's' + (i + 1), label: (noms || ['Série A', 'Série B'])[i], bindingId: null, cachedPoints: vals[i].map((y, k) => ({ x: xKind === 'date' ? dates[k] : cats[k], y })) }));
    series.forEach((s, i) => { st.seriesStyles[s.seriesKey] = Object.assign({ color: ['#24344B', '#317CDA'][i], lineWidthPt: 2, showMarkers: true }, (patch.series || {})[s.seriesKey] || {}); });
    return { elementId: 'x-' + type, kind: 'chart', name: type, bindings: [], layout: { x: 0, y: 0, width: 640 / size.widthPt, height: 300 / size.heightPt, rotation: 0 }, style: st,
      content: { chartType: type, xKind: xKind || 'category', series } };
  };
  const S = {
    s1: el('line', { style: { axisX: { show: true, title: null, min: '2026-01-01', max: '2026-07-31', timeScale: 'time', format: { kind: 'text', decimals: 0, currency: null } }, chartMargins: MARGES } }, 'date'),
    s2: el('column', { style: { axisY: { show: true, title: null, min: 0, max: 100, format: { kind: 'number', decimals: 0, currency: null }, labelStyle: { fontSizePt: 8, color: '#0000CC' } }, gridlines: GRILLE, gapWidthPct: 80 } }),
    s3: el('bar', { style: { chartMargins: MARGES, gridlines: GRILLE } }),
    s4: el('column', { style: { stacking: 'stacked', chartMargins: MARGES, axisY: { show: true, title: null, ticks: { majorStep: 25 }, format: { kind: 'number', decimals: 0, currency: null } }, gridlines: GRILLE } }),
    s5: el('column', { style: { gapWidthPct: 60 }, series: { s1: { markerSizePt: 11 }, s2: { chartType: 'line', markerSizePt: 11, showMarkers: true } } }),
    s6: el('area', { style: { chartMargins: MARGES, legendPosition: 'right' } }, 'category', ['Série à la désignation volontairement très longue pour la légende', 'Autre série tout aussi longue que la précédente pour tester']),
    s7: el('line', { style: { axisX: { show: true, title: null, min: '2026-02-01', max: '2026-07-31', timeScale: 'time', format: { kind: 'text', decimals: 0, currency: null } }, dataLabels: { show: true, position: 'auto', content: 'value', lastPointOnly: true } } }, 'date'),
    s8: el('column', { style: { axisY2: { show: true, title: null, min: null, max: null, format: { kind: 'number', decimals: 0, currency: null } } }, series: { s2: { chartType: 'line', axis: 'secondary' } } }),
  };
  const out = {};
  Object.keys(S).forEach(k => {
    const div = document.createElement('div'); document.body.appendChild(div);
    DeckMaker.workspace.charts.render(div, S[k]);
    const svg = div.firstChild, q = s => svg ? svg.querySelectorAll(s) : [];
    out[k] = { ok: !!svg, valid: !!svg && !!U.validateProject, rects: q('rect[data-chart-part="series"]').length, circles: q('circle[data-chart-part="series"]').length,
      rayons: [...new Set([...q('circle[data-chart-part="series"]')].map(c => c.getAttribute('r')))],
      gridV: [...q('[data-dm-grid="value"]')].map(n => n.getAttribute('style')), gridC: [...q('[data-dm-grid="category"]')].map(n => n.getAttribute('style')),
      largeur: [...new Set([...q('rect[data-chart-part="series"][data-chart-key="s1"]')].map(r => Math.round(parseFloat(r.getAttribute('width')) * 10) / 10))],
      legende: !!(svg && svg.textContent.indexOf('Série') !== -1), etiquettes: q('.dm-workspace-chart__datalabels text').length, labelsY: [...q('text.dm-workspace-chart__label[text-anchor=end]')].map(t => t.getAttribute('font-size')),
      y2: q('.dm-workspace-chart__label--y2').length, texte: svg ? svg.textContent.slice(0, 120) : '' };
    div.remove();
  });
  return out;
}"""


def test_scenarios_combines_rendu_workspace(atelier):  # noqa: F811
    """Les propriétés des deux lignées coexistent dans le rendu réel : dates + limites + marges, colonnes + axe Y + quadrillage + espacement, barres + marges + quadrillage
    par direction, empilé + graduations + marges, combiné + marqueurs, légende longue + marges, fenêtre temporelle + dernier point, deux axes."""
    page, ids = atelier
    o = page.evaluate(RENDU)
    assert all(v["ok"] for v in o.values()), o
    assert o["s1"]["circles"] == 10 and o["s1"]["gridV"] and not o["s1"]["gridC"]                                # 1 : courbe à dates, limites X, marges asymétriques
    assert o["s2"]["gridV"] and all("stroke:#112233" in x and "stroke-width:2" in x for x in o["s2"]["gridV"]) and o["s2"]["gridC"]   # 2 : quadrillage par rôle
    assert set(o["s2"]["labelsY"]) == {"8"} and o["s2"]["rects"] == 10                       # 2 : axe Y stylé, limites 0–100, données dessinées
    assert o["s3"]["rects"] == 10 and o["s3"]["gridV"] and o["s3"]["gridC"]                  # 3 : barres horizontales, quadrillage dans les deux directions
    assert o["s4"]["rects"] == 10 and o["s4"]["gridV"]                                       # 4 : empilé
    assert o["s5"]["rayons"] == ["5.5"] and o["s5"]["rects"] == 5                           # 5 : combiné, marqueurs 11 pt ; colonnes présentes
    assert o["s6"]["legende"] and o["s6"]["ok"]                                              # 6 : légende longue avec marges
    assert o["s7"]["circles"] == 8 and o["s7"]["etiquettes"] == 2                                                         # 7 : dernière observation étiquetée dans la fenêtre
    assert o["s8"]["y2"] == 7 and o["s8"]["circles"] == 5                                                                 # 8 : axe secondaire historique
    journal("p10_b10_rendu_scenarios", o)
