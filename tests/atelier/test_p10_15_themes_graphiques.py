"""P10-15 — éditeur de thèmes, onglet Graphiques : aperçu interactif des six types (moteur réel), sélection directe et accès rapide, contrôles contextuels,
palette synchronisée, rendu RÉEL des styles (attributs SVG / styles calculés), conservation lors du changement de type, enregistrement dans le catalogue
existant, anciens thèmes, isolation stricte du projet réel. Données synthétiques ; aucun objet réel modifié."""
import json
import os
from pathlib import Path

from playwright.sync_api import expect

from test_panneau_donnees import trame  # noqa: F401
from test_personnalisation import atelier, noeud  # noqa: F401
from test_p6_batch02_textes import capture

DLG = ".dm-theme-dialog"
SVG = f"{DLG} .dm-theme-charts__stage svg"
PAL = ["#24344B", "#317CDA", "#1AA789"]


def journal(nom, data):
    d = os.environ.get("TRAME_P6_AUDIT_DIR")
    if d:
        Path(d, nom + ".json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def projet(page, ids):
    p = page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", ids["projet"])
    p["trame"].pop("revision", None)
    return p


def catalogue(page):
    return page.evaluate("() => fetch('api/themes').then(r => r.json())")


def ouvrir(page, ids):
    noeud(page, ids["graphe"]).click()
    page.locator(".dm-workspace-ribbon").get_by_role("tab", name="Création de graphique", exact=True).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Palette").click()
    page.get_by_role("menuitem", name="Thèmes personnalisés…").click()
    expect(page.locator(f"{DLG} .dm-theme-charts")).to_be_visible()
    return page.locator(DLG)


def type_(page, nom):
    page.locator(DLG).get_by_role("button", name=nom, exact=True).first.click()


def champ(page, label):
    return page.locator(f"{DLG} .dm-theme-charts").get_by_label(label, exact=True)   # intégration : l'onglet Tableaux fusionné a ses propres champs (Police, Taille…)


def attrs_series(page, partie="series"):
    return page.evaluate("""p => [...document.querySelectorAll('.dm-theme-dialog .dm-theme-charts__stage svg [data-chart-part="' + p + '"][data-chart-key]')]
      .map(n => ({ key: n.getAttribute('data-chart-key'), tag: n.tagName, fill: n.getAttribute('fill'), stroke: n.getAttribute('stroke'), sw: n.getAttribute('stroke-width'), r: n.getAttribute('r') }))""", partie)


def cles(page):
    return sorted({x["key"] for x in attrs_series(page)})


def test_a_onglets_six_types_rendu_reel(atelier):  # noqa: F811
    page, ids = atelier
    avant = projet(page, ids)
    d = ouvrir(page, ids)
    assert [b.inner_text() for b in d.locator(".dm-theme-tab").all()] == ["Tableaux", "Graphiques"]
    assert d.locator(".dm-theme-tab.is-selected").inner_text() == "Graphiques"
    capture(page, "P10-15-menu-clair")
    sauver = d.get_by_role("button", name="Sauvegarder le thème").bounding_box()
    assert sauver["y"] + sauver["height"] <= page.viewport_size["height"]                          # bouton principal accessible sans défiler
    page.evaluate("document.documentElement.setAttribute('data-theme', 'dark')")
    capture(page, "P10-15-menu-sombre")
    page.evaluate("document.documentElement.removeAttribute('data-theme')")
    rendu = {}
    for nom, attendu in (("Colonnes", "rect"), ("Courbes", "path"), ("Aires", "path"), ("Combiné", None), ("Nuage", "circle")):
        type_(page, nom)
        s = attrs_series(page)
        rendu[nom] = s
        assert len(s) >= 3 and s[0]["key"] == "s1", (nom, s)
        if attendu:
            assert any(x["tag"] == attendu for x in s), (nom, s)
        assert [k for k in sorted({x["key"] for x in s})][:3] == ["s1", "s2", "s3"]
        capture(page, "P10-15-type-" + nom.lower().replace("é", "e"))
    assert {x["tag"] for x in rendu["Combiné"]} >= {"rect", "path"}                            # colonnes ET courbe
    type_(page, "Secteurs")
    parts = attrs_series(page, "slice")
    assert [p["key"] for p in parts] == ["p1", "p2", "p3"] and [p["fill"].upper() for p in parts] == PAL
    capture(page, "P10-15-type-secteurs")
    assert projet(page, ids) == avant                                                            # projet réel intact


def test_a2_onglet_tableaux_conserve(atelier):  # noqa: F811
    page, ids = atelier
    d = ouvrir(page, ids)
    d.locator(".dm-theme-tab", has_text="Tableaux").click()
    assert d.get_by_label("Nom du thème", exact=True).is_visible() and d.locator("[data-dm-th=lib]").is_visible()    # onglet Tableaux : contenu historique inchangé
    assert not d.locator(".dm-theme-charts").is_visible()
    capture(page, "P10-15-onglet-tableaux-inchange")
    d.locator(".dm-theme-tab", has_text="Graphiques").click()
    assert d.locator(".dm-theme-charts").is_visible()


def test_b_selection_directe_accès_rapide_et_contextuel(atelier):  # noqa: F811
    page, ids = atelier
    d = ouvrir(page, ids)
    badge = d.locator(".dm-theme-charts__badge")
    assert badge.inner_text() == "Série 1" and d.locator(f".dm-theme-charts__stage .dm-theme-sel").count() > 0
    page.locator(f"{SVG} [data-chart-part='series'][data-chart-key='s2']").first.click()
    assert badge.inner_text() == "Série 2" and champ(page, "Couleur de la série 2").input_value() == PAL[1]
    page.locator(f"{SVG} [data-chart-part='title']").click()
    assert badge.inner_text() == "Titre" and champ(page, "Police").count() == 1 and champ(page, "Gras").count() == 1
    capture(page, "P10-15-selection-titre")
    page.locator(f"{SVG} [data-chart-part='legend']").click()
    assert badge.inner_text() == "Légende"
    bb = page.locator(f"{SVG} .dm-workspace-chart__grid").nth(2).bounding_box()
    page.mouse.click(bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2)
    assert badge.inner_text() == "Quadrillage" and page.locator(f"{SVG} .dm-workspace-chart__grid.dm-theme-sel").count() > 0
    capture(page, "P10-15-selection-quadrillage")
    page.locator(f"{SVG} .dm-workspace-chart__label").first.click(force=True)
    assert badge.inner_text() == "Axes"
    capture(page, "P10-15-selection-axes")
    g1, g2 = (page.locator(f"{SVG} .dm-workspace-chart__grid").nth(i).bounding_box() for i in (1, 2))
    page.mouse.click(g1["x"] + 12, (g1["y"] + g2["y"]) / 2)                                           # entre deux lignes : fond de la zone de tracé
    assert badge.inner_text() == "Zone de tracé"
    d.locator(".dm-theme-charts__stage svg").click(position={"x": 4, "y": 4}, force=True)
    assert badge.inner_text() == "Fond global"
    # accès rapide : même sélection que le clic
    for libelle in ("Légende", "Titre", "Zone de tracé", "Fond global", "Quadrillage", "Axes", "Série 3"):
        d.locator(".dm-theme-charts__chips").get_by_role("button", name=libelle, exact=True).click()
        assert badge.inner_text() == libelle
    # secteurs : ni axes ni quadrillage ; sélection incompatible ramenée à la série 1, propriétés conservées en mémoire
    type_(page, "Secteurs")
    chips = [b.inner_text() for b in d.locator(".dm-theme-charts__chips button").all()]
    assert "Axes" not in chips and "Quadrillage" not in chips and "Fond global" in chips and "Titre" in chips
    assert badge.inner_text() == "Série 3" or badge.inner_text().startswith("Part")


def test_c_couleur_serie_2_palette_synchronisee_et_changement_de_type(atelier):  # noqa: F811
    page, ids = atelier
    d = ouvrir(page, ids)
    d.locator(".dm-theme-charts__chips").get_by_role("button", name="Série 2", exact=True).click()
    c = champ(page, "Couleur de la série 2")
    c.fill("#CC0000")
    c.press("Enter")
    s = {x["key"]: x["fill"].upper() for x in attrs_series(page)}
    assert s == {"s1": PAL[0], "s2": "#CC0000", "s3": PAL[2]}, s                                   # seule la série 2 change (rendu réel)
    assert d.locator(".dm-theme-charts__cardbody").nth(1).get_by_label("Série 2", exact=True).input_value() == "#CC0000"   # palette synchronisée
    pal2 = d.locator(".dm-theme-charts__cardbody").nth(1).get_by_label("Série 1", exact=True)
    pal = d.locator(".dm-theme-charts__cardbody").nth(1).get_by_label("Série 3", exact=True)
    pal.fill("#00AA00")
    pal.press("Enter")
    d.locator(".dm-theme-charts__chips").get_by_role("button", name="Série 3", exact=True).click()
    assert champ(page, "Couleur de la série 3").input_value() == "#00AA00"                          # et inversement
    # conservation lors du changement de type
    type_(page, "Courbes")
    champ(page, "Épaisseur du trait (pt) — toutes les séries").fill("7")
    champ(page, "Épaisseur du trait (pt) — toutes les séries").press("Enter")
    trait = lambda: {x["sw"] for x in attrs_series(page) if x["tag"] == "path" and x["fill"] == "none"}
    assert trait() == {"7"}
    type_(page, "Nuage")
    d.locator(".dm-theme-charts__chips").get_by_role("button", name="Série 1", exact=True).click()
    champ(page, "Taille des marqueurs (pt) — toutes les séries").fill("9")
    champ(page, "Taille des marqueurs (pt) — toutes les séries").press("Enter")
    assert {x["r"] for x in attrs_series(page) if x["tag"] == "circle"} == {"4.5"}      # rayon = taille / 2
    for t in ("Secteurs", "Colonnes", "Courbes"):
        type_(page, t)
    assert trait() == {"7"}                                                                         # trait retrouvé
    assert sorted({x["stroke"].upper() for x in attrs_series(page) if x["tag"] == "path" and x["fill"] == "none"}) == sorted([PAL[0], "#CC0000", "#00AA00"])
    type_(page, "Nuage")
    d.locator(".dm-theme-charts__chips").get_by_role("button", name="Série 1", exact=True).click()
    assert champ(page, "Taille des marqueurs (pt) — toutes les séries").input_value() == "9"       # marqueurs retrouvés après passage par Secteurs
    capture(page, "P10-15-avant-apres-type")


def test_d_titre_legende_fonds_quadrillage_rendus_reels(atelier):  # noqa: F811
    page, ids = atelier
    d = ouvrir(page, ids)
    d.locator(".dm-theme-charts__chips").get_by_role("button", name="Titre", exact=True).click()
    champ(page, "Police").select_option("Georgia")
    champ(page, "Taille (pt)").fill("22")
    champ(page, "Taille (pt)").press("Enter")
    champ(page, "Couleur du texte").fill("#AA3300")
    champ(page, "Couleur du texte").press("Enter")
    champ(page, "Gras").uncheck()
    st = page.evaluate("""() => { const t = document.querySelector('.dm-theme-dialog [data-chart-part="title"] text'), c = getComputedStyle(t);
      return { texte: t.textContent, ff: c.fontFamily, fs: c.fontSize, fill: c.fill, fw: c.fontWeight }; }""")
    assert st["texte"] == "Évolution des performances" and "Georgia" in st["ff"] and st["fs"] == "22px" and st["fill"] == "rgb(170, 51, 0)" and st["fw"] in ("400", "normal")
    d.locator(".dm-theme-charts__chips").get_by_role("button", name="Légende", exact=True).click()
    champ(page, "Couleur du texte").fill("#445566")
    champ(page, "Couleur du texte").press("Enter")
    leg = page.evaluate("""() => [...document.querySelectorAll('.dm-theme-dialog [data-chart-part="legend"] text')].map(t => ({ t: t.textContent.trim(), fill: getComputedStyle(t).fill }))""")
    assert [x["t"] for x in leg] == ["Série 1", "Série 2", "Série 3"] and {x["fill"] for x in leg} == {"rgb(68, 85, 102)"}     # noms intacts, couleur appliquée
    # deux fonds indépendants
    d.locator(".dm-theme-charts__chips").get_by_role("button", name="Fond global", exact=True).click()
    champ(page, "Couleur de fond").fill("#FFF3CD")
    champ(page, "Couleur de fond").press("Enter")
    champ(page, "Opacité (%)").fill("50")
    champ(page, "Opacité (%)").press("Enter")
    champ(page, "Couleur du contour").fill("#CC0000")
    champ(page, "Couleur du contour").press("Enter")
    champ(page, "Épaisseur du contour (pt)").fill("3")
    champ(page, "Épaisseur du contour (pt)").press("Enter")
    fond = page.evaluate("() => { const r = document.querySelector('.dm-theme-dialog .dm-theme-charts__stage svg > rect'); return { fill: r.getAttribute('fill'), op: r.getAttribute('fill-opacity') }; }")
    assert fond == {"fill": "#FFF3CD", "op": "0.5"}
    bord = page.evaluate("() => getComputedStyle(document.querySelector('.dm-theme-dialog .dm-theme-charts__stage')).borderTopWidth")
    assert bord != "0px"
    d.locator(".dm-theme-charts__chips").get_by_role("button", name="Zone de tracé", exact=True).click()
    assert champ(page, "Couleur de fond").input_value() == ""                                        # indépendant du fond global
    champ(page, "Couleur de fond").fill("#E6F4EA")
    champ(page, "Couleur de fond").press("Enter")
    champ(page, "Opacité (%)").fill("80")
    champ(page, "Opacité (%)").press("Enter")
    champ(page, "Couleur du contour").fill("#1D2939")
    champ(page, "Couleur du contour").press("Enter")
    plot = page.evaluate("() => { const r = document.querySelector('.dm-theme-dialog [data-chart-part=\"plotArea\"]'); return { fill: r.getAttribute('fill'), op: r.getAttribute('fill-opacity'), stroke: r.getAttribute('stroke') }; }")
    assert plot["fill"] == "#E6F4EA" and plot["op"] == "0.8" and (plot["stroke"] or "").upper() == "#1D2939"
    page.locator(".dm-theme-charts__chips").get_by_role("button", name="Fond global", exact=True).click()
    assert champ(page, "Couleur de fond").input_value() == "#FFF3CD"                                 # modifier l'un ne réinitialise pas l'autre
    capture(page, "P10-15-deux-fonds")
    d.locator(".dm-theme-charts__chips").get_by_role("button", name="Quadrillage", exact=True).click()
    champ(page, "Afficher — Quadrillage — axe des valeurs (horizontal)").uncheck()
    assert page.locator(f"{SVG} .dm-workspace-chart__grid").count() == 0
    champ(page, "Afficher — Quadrillage — axe des valeurs (horizontal)").check()
    assert page.locator(f"{SVG} .dm-workspace-chart__grid").count() > 0


def test_e_persistance_anciens_themes_et_isolation(atelier):  # noqa: F811
    page, ids = atelier
    # ancien thème graphique (palette de 4 couleurs, clés historiques non exposées) injecté via le mécanisme existant
    cat = catalogue(page)
    ancien = {"id": "ancien-test", "name": "Ancien", "style": {"palette": ["#112233", "#445566", "#778899", "#AABBCC"], "description": {"show": True, "position": "top"},
                                                               "dataLabels": {"show": True, "position": "above"}, "lineWidthPt": 2}}
    cat["chartThemes"] = [ancien]
    rep = page.evaluate("async c => (await fetch('api/themes', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ catalog: c, base: c.revision }) })).json()", cat)
    rev0 = rep["revision"]
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{ids['graphe']}']")
    page.evaluate("""async ([id, eid]) => {   // graphique réel : limites d'axe et titre personnalisés, styles individuels (doivent survivre à l'édition de thème)
      const p = await (await fetch('api/projets/' + id)).json();
      const e = p.slides.flatMap(s => s.elements).find(x => x.elementId === eid);
      e.style.axisY = Object.assign({}, e.style.axisY, { min: 0, max: 200 }); e.style.title = 'Titre perso'; e.style.showTitle = true;
      e.style.titleStyle = { color: '#AA3300', fontSizePt: 20 }; e.style.seriesStyles.s2 = Object.assign({}, e.style.seriesStyles.s2, { color: '#1BAF7A', lineWidthPt: 5 });
      const r = await fetch('api/projets/' + id, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ projet: p, auteur: 'Test', base: p.trame.revision }) });
      if (!r.ok) throw Error(await r.text()); }""", [ids["projet"], ids["graphe"]])
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{ids['graphe']}']")
    avant = projet(page, ids)
    d = ouvrir(page, ids)
    page.keyboard.press("Escape")
    assert catalogue(page)["revision"] == rev0                                                   # ouvrir / fermer : thème enregistré intact
    d = ouvrir(page, ids)
    d.locator("[data-dm-th=lib-item][data-id='ancien-test']").click()   # P10-16 : panneau Mes thèmes
    assert d.get_by_label("Nom du thème graphique").input_value() == "Ancien"
    assert len(cles(page)) == 4 and [x["fill"].upper() for x in attrs_series(page) if x["tag"] == "rect" and x["key"] in ("s1", "s2", "s3", "s4")][::6] == ["#112233", "#445566", "#778899", "#AABBCC"]   # palette historique conservée (n > 3)
    assert catalogue(page)["revision"] == rev0
    # modification + sauvegarde (mécanisme existant) : clés historiques conservées, nouvelles propriétés enregistrées
    d.locator(".dm-theme-charts__chips").get_by_role("button", name="Série 2", exact=True).click()
    champ(page, "Couleur de la série 2").fill("#CC0000")
    champ(page, "Couleur de la série 2").press("Enter")
    d.locator(".dm-theme-charts__chips").get_by_role("button", name="Titre", exact=True).click()
    champ(page, "Taille (pt)").fill("18")
    champ(page, "Taille (pt)").press("Enter")
    d.get_by_role("button", name="Sauvegarder le thème").click()
    expect(d.locator("p[role=status]").last).to_contain_text("enregistré")
    c1 = catalogue(page)
    rec = next(t for t in c1["chartThemes"] if t["id"] == "ancien-test")
    assert rec["style"]["palette"] == ["#112233", "#CC0000", "#778899", "#AABBCC"] and rec["style"]["titleStyle"] == {"fontSize" if False else "fontSizePt": 18}
    assert rec["style"]["description"] == ancien["style"]["description"] and rec["style"]["dataLabels"] == ancien["style"]["dataLabels"] and rec["style"]["lineWidthPt"] == 2
    assert c1["revision"] == rev0 + 1
    # nouveau thème, sérialisé puis rechargé (F5)
    d.locator("[data-dm-th=lib-new]").click()
    d.get_by_label("Nom du thème graphique").fill("Thème Acme AM")
    d.locator(".dm-theme-charts__chips").get_by_role("button", name="Fond global", exact=True).click()
    champ(page, "Couleur de fond").fill("#F2F4F7")
    champ(page, "Couleur de fond").press("Enter")
    d.get_by_role("button", name="Sauvegarder le thème").click()
    expect(d.locator("p[role=status]").last).to_contain_text("enregistré")
    c2 = catalogue(page)
    nouveau = next(t for t in c2["chartThemes"] if t["name"] == "Thème Acme AM")
    journal("p10_15_theme_enregistre", nouveau)
    assert nouveau["style"]["background"] == "#F2F4F7" and nouveau["style"]["palette"] == PAL
    assert "content" not in nouveau["style"] and "series" not in nouveau["style"] and "axisY" not in nouveau["style"]   # apparence seulement
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{ids['graphe']}']")
    d = ouvrir(page, ids)
    d.locator(f"[data-dm-th=lib-item][data-id='{nouveau['id']}']").click()
    d.locator(".dm-theme-charts__chips").get_by_role("button", name="Fond global", exact=True).click()
    assert champ(page, "Couleur de fond").input_value() == "#F2F4F7"
    capture(page, "P10-15-apres-rechargement")
    # isolation : projet réel strictement identique, aucune opération d'historique du projet
    assert projet(page, ids) == avant
    page.keyboard.press("Escape")
    assert page.locator(".dm-workspace-slide [data-dm-element-id]").count() >= 5
    page.keyboard.press("Control+z")
    assert projet(page, ids) == avant
    journal("p10_15_isolation_projet", {"identique": True, "elements": len(avant["slides"][0]["elements"])})


def test_f_palette_plus_de_trois_series_et_fenetre_reduite(atelier):  # noqa: F811
    page, ids = atelier
    d = ouvrir(page, ids)
    for _ in range(3):
        d.get_by_role("button", name="+ Couleur").click()
    assert len(cles(page)) == 6                                                                   # n séries = longueur de la palette
    rows = d.locator(".dm-theme-charts__cardbody").nth(1).locator("input[aria-label^='Série']").count()
    assert rows == 6
    for _ in range(6):
        if d.get_by_role("button", name="+ Couleur").is_enabled():
            d.get_by_role("button", name="+ Couleur").click()
    assert d.get_by_role("button", name="+ Couleur").is_disabled() and len(cles(page)) == 12   # plafond 12 couleurs : chaque couleur est représentée (D1)
    page.set_viewport_size({"width": 760, "height": 600})
    b = d.bounding_box()
    assert b["x"] >= 0 and b["x"] + b["width"] <= 760
    fermer = d.get_by_role("button", name="Fermer").locator("visible=true")
    fermer.scroll_into_view_if_needed()
    assert fermer.is_visible()
    capture(page, "P10-15-fenetre-reduite")


def test_g_parite_js_python_du_contrat(atelier):  # noqa: F811
    """Mêmes cas que tests/test_p10_15_themes_contrat.py : validCatalog (JS) == themes.validate (Python), hors NaN (non sérialisable en JSON)."""
    import copy, sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))                                  # tests/ (modules Python hors navigateur)
    from p10_15_cas_contrat import CAS, CAS_STYLES, catalogue
    page, ids = atelier
    bilan = {}
    for nom, liste, valide in CAS + CAS_STYLES:
        if "NaN" in nom:
            continue
        c = catalogue(copy.deepcopy(liste))
        js = page.evaluate("c => DeckMaker.workspace.colorPalette.validCatalog(c)", c)
        bilan[nom] = {"attendu": valide, "js": js}
        assert js is valide, (nom, js)
    journal("p10_15_parite_contrat_js_python", bilan)
